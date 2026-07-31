import subprocess
import sys


def run_once(seed, nodes=5, duration=30):
    result = subprocess.run(
        [sys.executable, "run.py", "--seed", str(seed), "--nodes", str(nodes), "--duration", str(duration)],
        capture_output=True, text=True,
    )
    lines = [l for l in result.stdout.splitlines() if not l.startswith("wall_time_s")]
    return result.returncode, lines


def test_same_seed_produces_identical_run():
    code1, out1 = run_once(7)
    code2, out2 = run_once(7)
    assert code1 == code2
    assert out1 == out2


def test_different_seeds_can_diverge():
    _, out1 = run_once(1)
    _, out2 = run_once(2)
    assert out1 != out2


def test_seed_sweep_finds_no_violations():
    for seed in range(1, 25):
        code, out = run_once(seed, duration=25)
        assert code == 0, f"seed {seed} violated an invariant:\n" + "\n".join(out)


def test_larger_cluster_is_stable():
    for nodes in (3, 5, 7):
        code, out = run_once(seed=3, nodes=nodes, duration=30)
        assert code == 0, f"nodes={nodes} violated an invariant:\n" + "\n".join(out)
