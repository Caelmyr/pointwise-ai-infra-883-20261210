"""Weighted statistics and preflight coverage."""
from .coverage import dispersion, overlap, pass_balance, source_contributions, unsupported_slices
from .moments import Mass, collapse, combine_buckets, pair, summarize
from .influence import compare_passes, residual_envelope
