"""Python 실행 결과를 CSV·JSON·그래프로 저장하고 화면에 표시한다.

그래프의 값은 이번 실행에서 계산한 응답과 검증 표본에서 직접 구한다.
미분·적분 그래프는 PID 계산식과 동일한 초기값·사다리꼴·차분 규약을 쓴다.
"""
from pathlib import Path
import csv
import json

import numpy as np

from pid_core import validate_config


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def _write_rows(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _validation(predictions, report):
    """학습에 쓰지 않은 유효 표본에서 R²를 재계산한다. 음수도 그대로 둔다."""
    scored = [p for p in predictions if p["split"] == "validation" and p["stable"]
              and p["actual_log_cost"] is not None and p["predicted_log_cost"] is not None
              and np.isfinite(p["actual_log_cost"]) and np.isfinite(p["predicted_log_cost"])]
    actual = np.array([p["actual_log_cost"] for p in scored])
    predicted = np.array([p["predicted_log_cost"] for p in scored])
    residual = predicted - actual
    total = float(np.sum((actual - actual.mean())**2)) if len(actual) >= 2 else 0.0
    r2 = float(1 - np.sum(residual**2) / total) if total > 1e-12 else None
    stats = {"n_scored": len(scored), "r2_log_cost": r2,
             "rmse_log_cost": float(np.sqrt(np.mean(residual**2))) if len(scored) else None,
             "mae_log_cost": float(np.mean(np.abs(residual))) if len(scored) else None}
    expected = report["validation"]
    same_score = r2 is None and expected["r2_log_cost"] is None
    if r2 is not None and expected["r2_log_cost"] is not None:
        same_score = np.isclose(r2, expected["r2_log_cost"], rtol=1e-10, atol=1e-12)
    if len(scored) != expected["n_scored"] or not same_score:
        raise ValueError("검증 표본과 머신러닝 보고서의 R²가 일치하지 않습니다.")
    return actual, predicted, {**expected, **stats}


def _cumulative_trapezoid(values, dt):
    # 각 이웃 표본 사이 사다리꼴 면적을 차례로 누적한다. 시작 면적은 0이다.
    return np.r_[0.0, np.cumsum(0.5 * dt * (values[:-1] + values[1:]))]


def _pid_terms(response, config):
    error = np.asarray(response["e"], dtype=float)
    dt = config["sim"]["dt"]
    pid = config["pid"]
    integral = _cumulative_trapezoid(error, dt)
    derivative = np.zeros_like(error)
    alpha = pid["tf"] / (pid["tf"] + dt)
    for k in range(1, len(error)):
        derivative[k] = alpha * derivative[k-1] + (error[k] - error[k-1]) / (pid["tf"] + dt)
    return pid["kp"] * error, pid["ki"] * integral, pid["kd"] * derivative


def export_result(input_config, optimization, directory, show=True):
    """최적화 결과와 4개 PNG를 저장한다. show=False이면 창 없이 실행한다."""
    # GUI 안에서 저장할 때도 실행 중인 Tk 그래프의 backend를 바꾸지 않는다.
    plt = None
    if show:
        import matplotlib.pyplot as plt

    config = validate_config(input_config)
    best = validate_config(optimization["config"])
    for section in ("plant", "sim", "objective"):
        if config[section] != best[section]:
            raise ValueError("입력 설정과 최적화 결과의 모델·시뮬레이션 조건이 다릅니다.")
    if config["pid"]["tf"] != best["pid"]["tf"]:
        raise ValueError("입력 설정과 최적화 결과의 미분 필터 시정수가 다릅니다.")
    before, after = optimization["before"], optimization["after"]
    actual, predicted, validation = _validation(optimization["surrogate_predictions"], optimization["ml_report"])
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    objective = best["objective"]
    summary = {"objective": objective, "initial_pid": before["config"]["pid"],
               "optimized_pid": best["pid"], "before": before["metrics"], "after": after["metrics"],
               "ml_validation": validation, "seed": optimization["seed"],
               "evaluations": optimization["evaluations"], "bounds": optimization["bounds"]}
    json_outputs = {"input_config.json": config, "optimized_config.json": best,
                    "metrics.json": summary, "ml_report.json": optimization["ml_report"],
                    "optimization_history.json": optimization["history"]}
    for name, value in json_outputs.items():
        _write_json(directory / name, value)
    for name, response in (("response_initial.csv", before), ("response_optimized.csv", after)):
        fields = ["t", "y", "u", "e"]
        rows = (dict(zip(fields, values)) for values in zip(*(response[key] for key in fields)))
        _write_rows(directory / name, fields, rows)
    schemas = {
        "dataset.csv": ("dataset", ["iteration", "kp", "ki", "kd", "cost", "raw_cost", "stable", "eligible",
                                     "spectral_radius", "phase", "split", "source"]),
        "surrogate_predictions.csv": ("surrogate_predictions", ["iteration", "kp", "ki", "kd", "actual_log_cost",
                                                                  "predicted_log_cost", "predicted_std", "stable", "split"]),
        "optimization_history.csv": ("history", ["iteration", "cost", "best_cost", "gains", "stable", "phase", "split", "source"]),
    }
    for name, (key, fields) in schemas.items():
        _write_rows(directory / name, fields, optimization[key])

    figures = build_figures(optimization, pyplot=plt)
    try:
        for name, fig in figures:
            fig.savefig(directory / name, dpi=170)
        if show:
            plt.show()
    finally:
        for _, fig in figures:
            if plt is not None:
                plt.close(fig)
            else:
                fig.clear()
    files = [*json_outputs, "response_initial.csv", "response_optimized.csv", *schemas, *(name for name, _ in figures)]
    return {"directory": str(directory), "files": sorted(files), "metrics": summary}


class _FigureFactory:
    """별도 창을 만들지 않고 GUI 삽입·파일 저장용 Figure를 생성한다."""
    @staticmethod
    def subplots(nrows=1, ncols=1, *, figsize=None, sharex=False, layout=None):
        from matplotlib.figure import Figure
        fig = Figure(figsize=figsize, layout=layout)
        return fig, fig.subplots(nrows, ncols, sharex=sharex)


def build_figures(optimization, pyplot=None):
    """CLI, 데스크톱 화면, PNG 저장에서 같은 네 그래프를 사용한다."""
    import matplotlib
    factory = pyplot if pyplot is not None else _FigureFactory
    config = optimization["config"]
    actual, predicted, validation = _validation(
        optimization["surrogate_predictions"], optimization["ml_report"])
    styles = {"font.size": 10, "axes.titlesize": 12, "axes.spines.top": False,
              "axes.spines.right": False, "figure.facecolor": "white", "axes.grid": True,
              "grid.alpha": 0.22, "lines.linewidth": 1.8}
    with matplotlib.rc_context(styles):
        return [
            ("01_response.png", _response_figure(factory, optimization["before"], optimization["after"], config)),
            ("02_calculus.png", _calculus_figure(factory, optimization["before"], optimization["after"], config)),
            ("03_ml_validation.png", _validation_figure(factory, actual, predicted, validation, config["objective"])),
            ("04_optimization.png", _optimization_figure(factory, optimization, config["objective"])),
        ]


def _response_figure(plt, before, after, config):
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True, layout="constrained")
    for label, response, color in (("Initial PID", before, "#7c8796"), ("Optimized PID", after, "#1268a8")):
        status = "" if response["metrics"]["stable"] else " (unstable)"
        axes[0].plot(response["t"], response["y"], label=label + status, color=color)
        axes[1].plot(response["t"], response["u"], label=label + status, color=color)
    axes[0].axhline(config["sim"]["setpoint"], color="#30343b", linestyle="--", label="Setpoint")
    axes[0].set(title="Closed-loop response before and after PID optimization", ylabel="Output y(t)")
    axes[1].set(xlabel="Time (s)", ylabel="Control input u(t)")
    for ax in axes:
        ax.legend(loc="best")
    return fig


def _calculus_figure(plt, before, after, config):
    fig, axes = plt.subplots(3, 1, figsize=(10, 10), sharex=True, layout="constrained")
    objective = config["objective"]
    dt = config["sim"]["dt"]
    for label, response, color in (("Initial PID", before, "#7c8796"), ("Optimized PID", after, "#1268a8")):
        t = np.asarray(response["t"])
        error = np.asarray(response["e"], dtype=float)
        integrand = t * np.abs(error) if objective == "ITAE" else error**2
        axes[0].plot(t, error, label=label, color=color)
        axes[1].plot(t, _cumulative_trapezoid(integrand, dt), label=label, color=color)
    axes[0].set(title="Calculus in the controller and objective", ylabel="Error e(t) = r - y(t)")
    formula = r"$\int_0^t \tau |e(\tau)|\,d\tau$" if objective == "ITAE" else r"$\int_0^t e(\tau)^2\,d\tau$"
    axes[1].set(ylabel=f"Cumulative {objective}", title=formula)
    terms = _pid_terms(after, config)
    for values, label, color in zip(terms, ("P = Kp e", "I = Ki integral(e)", "D = Kd filtered derivative(e)"),
                                    ("#1268a8", "#c57516", "#3b8258")):
        axes[2].plot(after["t"], values, label=label, color=color)
    axes[2].plot(after["t"], after["u"], "--", color="#30343b", label="u = P + I + D", linewidth=1.1)
    axes[2].set(ylabel="Optimized PID contributions", xlabel="Time (s)")
    for ax in axes:
        ax.legend(loc="best")
    return fig


def _validation_figure(plt, actual, predicted, validation, objective):
    fig, ax = plt.subplots(figsize=(8, 7), layout="constrained")
    r2 = validation["r2_log_cost"]
    score = f"{r2:.6f}" if r2 is not None else "undefined"
    ax.set(title=f"Gaussian process validation on held-out PID settings\nR² = {score}   |   n = {len(actual)}",
           xlabel=f"Simulated log(1 + {objective})", ylabel=f"Predicted log(1 + {objective})")
    if len(actual):
        low = min(actual.min(), predicted.min())
        high = max(actual.max(), predicted.max())
        pad = max((high-low)*0.08, 1e-6*max(1, abs(low)))
        limits = [low-pad, high+pad]
        ax.plot(limits, limits, "--", color="#68727f", label="Perfect prediction")
        ax.scatter(actual, predicted, s=48, color="#1268a8", alpha=0.85, label="Held-out PID settings")
        ax.set(xlim=limits, ylim=limits, aspect="equal")
        ax.legend(loc="best")
    else:
        ax.text(0.5, 0.5, "No finite, stable validation predictions", ha="center", va="center", transform=ax.transAxes)
    if len(actual) and r2 is None:
        ax.text(0.5, 0.04, "R² requires at least two samples with sufficient target variation.",
                ha="center", transform=ax.transAxes, fontsize=9)
    return fig


def _optimization_figure(plt, optimization, objective):
    fig, ax = plt.subplots(figsize=(10, 6), layout="constrained")
    # 검증 표본은 최선 PID 선택에서 제외되므로 탐색 이력에도 넣지 않는다.
    rows = [row for row in optimization["dataset"] if row["split"] == "train" and row["eligible"]]
    if rows:
        iterations = [row["iteration"] for row in rows]
        costs = np.array([row["raw_cost"] for row in rows])
        ax.scatter(iterations, costs, color="#8aaac1", s=25, alpha=0.7, label="Stable evaluated candidates")
        ax.step(iterations, np.minimum.accumulate(costs), where="post", color="#1268a8", label="Best observed cost")
        if np.all(costs > 0):
            ax.set_yscale("log")
        ax.legend(loc="best")
    else:
        ax.text(0.5, 0.5, "No stable training candidates", ha="center", va="center", transform=ax.transAxes)
    ax.set(title="PID search using simulation and Gaussian process predictions",
           xlabel="Simulation evaluation number (training only)", ylabel=f"{objective} cost")
    return fig
