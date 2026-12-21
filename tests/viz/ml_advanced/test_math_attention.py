import numpy as np
import pytest

from manimate.viz.ml_advanced._math import (attention_output, attention_scores, attention_weights, kv_cache_steps,
                                            pe_components, qkv_project, sinusoidal_pe)

RNG = np.random.default_rng(0)


def test_qkv_shapes_and_weight_check():
    X, W = RNG.normal(size=(4, 8)), RNG.normal(size=(8, 3))
    Q, K, V = qkv_project(X, W, W, W)
    assert Q.shape == K.shape == V.shape == (4, 3)
    with pytest.raises(ValueError, match="d_model"):
        qkv_project(X, W[:5], W, W)


def test_softmax_rows_sum_to_one_and_causal_mask_zeroes_the_future():
    Q, K = RNG.normal(size=(5, 4)), RNG.normal(size=(5, 4))
    assert np.allclose(attention_weights(Q, K).sum(axis=1), 1.0)
    W = attention_weights(Q, K, causal=True)
    assert np.allclose(W.sum(axis=1), 1.0) and np.all(np.triu(W, k=1) == 0)
    assert np.isinf(attention_scores(Q, K, causal=True)[0, 1])


def test_scaling_divides_by_sqrt_dk_and_output_is_a_weighted_sum_of_values():
    Q = K = np.eye(4)
    assert attention_scores(Q, K, scale=True)[0, 0] == pytest.approx(0.5)
    V = RNG.normal(size=(4, 2))
    assert np.allclose(attention_output(Q, K, V), attention_weights(Q, K) @ V)


def test_positional_encoding_first_row_values_and_bounds():
    pe = sinusoidal_pe(10, 8)
    assert np.allclose(pe[0], [0, 1, 0, 1, 0, 1, 0, 1]) and np.all(np.abs(pe) <= 1)
    with pytest.raises(ValueError):
        sinusoidal_pe(0, 8)


def test_pe_components_rebuild_the_matrix_row_and_frequencies_fall():
    comps = pe_components(5, 8)
    assert np.allclose([c.value for c in comps], sinusoidal_pe(6, 8)[5])
    omegas = [c.omega for c in comps[::2]]
    assert omegas == sorted(omegas, reverse=True) and omegas[0] == 1.0


def test_kv_cache_work_with_and_without_a_cache():
    steps = kv_cache_steps(6)
    assert sum(s.work_with_cache for s in steps) == 6
    assert sum(s.work_without_cache for s in steps) == 6 * 7 // 2
    assert steps[3].attended == (0, 1, 2, 3) and steps[3].cached == (0, 1, 2)


def test_sliding_window_evicts_the_oldest_token():
    steps = kv_cache_steps(6, window=3)
    assert steps[1].evicted is None and steps[3].evicted == 0 and steps[5].attended == (3, 4, 5)
    assert all(len(s.attended) <= 3 for s in steps)
    with pytest.raises(ValueError):
        kv_cache_steps(3, window=0)


def test_cross_attention_is_invariant_to_key_value_permutation():
    Q = np.array([[1.0, 0.0], [0.0, 1.0]])
    K = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 1.0]])
    V = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])
    order = [2, 0, 1]
    weights = attention_weights(Q, K)
    reordered = attention_weights(Q, K[order])
    assert weights.shape == (2, 3)
    assert np.allclose(reordered, weights[:, order])
    assert np.allclose(attention_output(Q, K, V), attention_output(Q, K[order], V[order]))


def test_cross_attention_uniform_weights_and_shape_errors():
    Q = np.zeros((2, 2))
    K = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
    V = np.array([[1.0, 3.0], [4.0, 6.0], [7.0, 9.0]])
    assert np.allclose(attention_weights(Q, K), np.full((2, 3), 1 / 3))
    assert np.allclose(attention_output(Q, K, V), [[4.0, 6.0], [4.0, 6.0]])
    with pytest.raises(ValueError, match="one row per key"):
        attention_output(Q, K, V[:2])
    with pytest.raises(ValueError, match="as many queries as keys"):
        attention_scores(Q, K, causal=True)


def test_causal_attention_ignores_future_keys_and_values():
    Q = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
    K = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
    V = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])
    baseline = attention_output(Q, K, V, causal=True)
    K_future = K.copy()
    V_future = V.copy()
    K_future[2] = [100.0, -100.0]
    V_future[2] = [999.0, 999.0]
    changed = attention_output(Q, K_future, V_future, causal=True)
    assert np.allclose(baseline[:2], changed[:2])
    assert not np.allclose(baseline[2], changed[2])
  
