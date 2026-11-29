"""Translate different decoder libraries into the same experiment interface.

latency_study.py asks each adapter to:
  decode(syndrome) -> return estimated logical flips (the timed operation)
  inspect(...) -> explain/check the candidate correction (outside the timer)
  check_repeated_predictions(...) -> cross-check results (outside the timer)

The actual algorithms come from PyMatching and LDPC. These classes prepare their
inputs, translate their outputs, and expose diagnostics; they don't reimplement
blossom, belief propagation, or union-find from scratch.
"""
import numpy as np
from scipy.sparse import csc_matrix
import pymatching

MATCHING_MODES = ['mwpm']
# These names are the choices I can pass to --decoders in the main script.
LDPC_MODES = ['bp-osd', 'union-find']
ALL_DECODERS = MATCHING_MODES + LDPC_MODES


def error_model_matrices(model):
    """One column per independent DEM mechanism, preserving its full joint effect.

    Decomposition separators do NOT split one correlated mechanism into several
    independent errors. Equal detector patterns with different logical flips must
    also remain distinct. Identical full mechanisms combine by XOR probability.
    """
    # A mechanism means one possible error effect in Stim's model. Its label
    # contains BOTH the detectors it flips and the logical observables it flips.
    # Flips combine by XOR: applying a flip twice cancels it.
    mechanisms = {}
    for instruction in model.flattened():
        if instruction.type != 'error':
            continue
        detectors, observables = set(), set()
        for target in instruction.targets_copy():
            if target.is_relative_detector_id():
                detectors.symmetric_difference_update([target.val])
            elif target.is_logical_observable_id():
                observables.symmetric_difference_update([target.val])
        # The '^' separator is only a decomposition hint. Keep the complete
        # mechanism together; splitting it would discard its correlations.
        key = (tuple(sorted(detectors)), tuple(sorted(observables)))
        probability = instruction.args_copy()[0]
        previous = mechanisms.get(key, 0.)
        # Identical effects cancel when both happen. Add the probabilities of
        # exactly one occurring, not the probability of at least one occurring.
        mechanisms[key] = previous*(1-probability) + probability*(1-previous)
    mechanisms = {k:p for k,p in mechanisms.items() if p > 0}

    def matrix(which, row_count):
        # Store only nonzero entries because most entries are zero. which=0
        # chooses detector effects; which=1 chooses logical effects.
        rows, columns = [], []
        for column, key in enumerate(mechanisms):
            for row in key[which]:
                rows.append(row)
                columns.append(column)
        return csc_matrix((np.ones(len(rows),dtype=np.uint8),(rows,columns)),
                          shape=(row_count,len(mechanisms)))

    # checks: rows are detector bits; columns are possible error mechanisms.
    # logicals: tells us which logical flips those same mechanisms would cause.
    # For a candidate binary vector e, checks @ e modulo 2 should be the syndrome;
    # logicals @ e modulo 2 gives the decoder's predicted logical flips.
    checks = matrix(0,model.num_detectors)
    logicals = matrix(1,model.num_observables)
    priors = np.array(list(mechanisms.values()))
    description = [dict(detectors=list(k[0]),observables=list(k[1]),probability=p)
                   for k,p in mechanisms.items()]
    return checks, logicals, priors, description


class MatchingAdapter:
    """Standard PyMatching MWPM; the active study uses three decoder choices."""
    def __init__(self, model):
        # self holds this decoder's settings between method calls. __init__ runs
        # once when the experiment constructs the adapter.
        self.decoder = pymatching.Matching.from_detector_error_model(model)
        self.detectors = model.num_detectors
        self.observables = model.num_observables

    def decode(self, syndrome):
        return self.decoder.decode(syndrome)

    def inspect(self, syndrome, prediction, details=True):
        # Ask for the selected edges, then independently add up their effects.
        # A boundary (-1) is not an actual detector, so it is skipped in parity.
        edges = self.decoder.decode_to_edges_array(syndrome)
        parity = np.zeros(self.detectors,dtype=np.uint8)
        edge_prediction = np.zeros(self.observables,dtype=np.uint8)
        for edge in edges:
            a,b = map(int,edge)
            for node in (a,b):
                if node >= 0:
                    parity[node] ^= 1
            data = self.decoder.get_boundary_edge_data(max(a,b)) if min(a,b)<0 else self.decoder.get_edge_data(a,b)
            for fault in data['fault_ids']:
                edge_prediction[fault] ^= 1
        if not np.array_equal(edge_prediction,prediction) or not np.array_equal(parity,syndrome):
            raise RuntimeError('Matching correction verification failed')
        if not details:
            return dict(syndrome_explained=True, fallback_used=None)
        return dict(correction_edges=edges.tolist(),correction_mechanisms=None,
                    syndrome_explained=True,bp_converged=None,bp_iterations=None,fallback_used=None)

    def check_repeated_predictions(self, inputs, predictions):
        batch = self.decoder.decode_batch(inputs)
        if not np.array_equal(batch,predictions):
            raise RuntimeError('Batch and single-shot predictions disagree')


class LdpcAdapter:
    """BP and clustering methods, using matrices rather than a matching graph."""
    def __init__(self, model, name, max_iterations):
        from ldpc import BpOsdDecoder, UnionFindDecoder
        self.name = name
        self.checks,self.logicals,self.priors,self.mechanisms = error_model_matrices(model)
        self.last_correction = None
        self.decoder = None
        if self.checks.shape[1] == 0:
            return  # Zero-noise controls have an empty error model.
        # Fix the BP settings so comparisons are reproducible. 'parallel' refers
        # to the message-update schedule; omp_thread_count=1 uses one CPU thread.
        parameters = dict(error_channel=self.priors.tolist(),max_iter=max_iterations,
            bp_method='minimum_sum',ms_scaling_factor=.625,schedule='parallel',
            omp_thread_count=1,input_vector_type='syndrome')
        if name == 'bp-osd':
            # Try BP first; order-zero OSD supplies a fallback when needed.
            self.decoder = BpOsdDecoder(self.checks,osd_method='OSD_0',osd_order=0,**parameters)
        elif name == 'union-find':
            # Generalized cluster inversion, not an FPGA surface-code peeling engine.
            self.decoder = UnionFindDecoder(self.checks,uf_method='inversion')

    def decode(self, syndrome):
        if self.decoder is None:
            correction = np.zeros(0,dtype=np.uint8)
        else:
            correction = self.decoder.decode(syndrome)
        # LDPC returns estimated error mechanisms, not logical flips directly.
        # Copy the candidate so the next library call cannot overwrite it.
        self.last_correction = np.asarray(correction,dtype=np.uint8).copy()
        # Include logical projection in latency: every adapter returns logical flips.
        # @ multiplies the matrix by the error estimate; % 2 keeps binary parity.
        return np.asarray(self.logicals @ self.last_correction,dtype=np.uint8).reshape(-1) % 2

    def inspect(self, syndrome, prediction, details=True):
        # Does the candidate actually recreate the syndrome? BP may hit its
        # iteration cap without doing so; record that instead of hiding it.
        reproduced = np.asarray(self.checks @ self.last_correction).reshape(-1) % 2
        projected = np.asarray(self.logicals @ self.last_correction).reshape(-1) % 2
        if not np.array_equal(projected,prediction):
            raise RuntimeError('LDPC correction and returned logical prediction disagree')
        explained = np.array_equal(reproduced,syndrome)
        converged = getattr(self.decoder,'converge',None)
        if converged is not None:
            converged = bool(converged)
        fallback = (not converged) if converged is not None and self.name == 'bp-osd' else None
        if not details:
            return dict(syndrome_explained=bool(explained), fallback_used=fallback)
        return dict(correction_edges=None,
            correction_mechanisms=np.flatnonzero(self.last_correction).tolist(),
            correction_mechanism_details=[self.mechanisms[i] for i in np.flatnonzero(self.last_correction)],
            syndrome_explained=bool(explained),bp_converged=converged,
            bp_iterations=int(self.decoder.iter) if hasattr(self.decoder,'iter') else None,
            fallback_used=fallback)

    def check_repeated_predictions(self, inputs, predictions):
        # LDPC has no equivalent batch API here; check deterministic replay instead.
        for syndrome, expected in zip(inputs,predictions):
            if not np.array_equal(self.decode(syndrome),expected):
                raise RuntimeError('LDPC replay and first prediction disagree')


def make_decoder(name, model, max_iterations=30):
    """Select the adapter by name; the main experiment needs no library details."""
    if name in MATCHING_MODES:
        return MatchingAdapter(model)
    if name in LDPC_MODES:
        return LdpcAdapter(model,name,max_iterations)
    raise ValueError(f'Unknown decoder: {name}')
