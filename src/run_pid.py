"""미분·적분과 머신러닝을 이용한 PID 최적화.

아래 NUM, DEN, DELAY_S를 수정하고 이 파일을 실행하세요.
결과 그래프는 화면에 표시하고 프로젝트의 results 폴더에도 저장합니다.
"""
from pathlib import Path
import argparse
import json
import sys

from pid_core import optimize, validate_config
from pid_io import export_result

# 전달함수 G(s) = NUM(s) / DEN(s) * exp(-DELAY_S * s)
# 계수는 s의 내림차순. 예를 들어 s² + 2는 [1, 0, 2].
NUM = [-40, 100]  # 분자 100(1 - 0.4s)
DEN = [0.008, 0.49496, 5.13676, 22.2008576, 142.762248,
       241.20472, 523.7, 596.2, 100]  # 분모 8차 다항식
DELAY_S = 0.3     # exp(-0.3s). 시간지연이 없으면 0

# 실험 조건과 최적화 전 비교할 PID
INITIAL_PID = {"kp": 0.1, "ki": 0.05, "kd": 0.02, "tf": 0.05}
SIMULATION = {"dt": 0.01, "horizon": 30.0, "setpoint": 1.0}
OBJECTIVE = "ITAE"  # ITAE = ∫t|e|dt, ISE = ∫e²dt
BOUNDS = [[0, 10], [0, 5], [0, 5]]  # Kp, Ki, Kd의 탐색 범위
BUDGET = 180       # 초기 데이터·ML 추천·검증을 합친 시뮬레이션 횟수
SEED = 42         # 난수 시드를 고정해 결과 재현

# 파일 자신의 위치를 기준으로 하므로 실행 폴더를 옮겨도 경로를 찾습니다.
PROJECT_DIR = Path(__file__).resolve().parent.parent


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="미분·적분 + 머신러닝 PID 최적화")
    parser.add_argument("--config", type=Path, help="입력 JSON. 지정하면 위 코드의 모델·PID·실험 조건 대신 사용")
    parser.add_argument("--objective", choices=["ITAE", "ISE"], help="목적함수 선택")
    parser.add_argument("--budget", type=int, default=BUDGET)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--kp-bounds", type=float, nargs=2, default=BOUNDS[0])
    parser.add_argument("--ki-bounds", type=float, nargs=2, default=BOUNDS[1])
    parser.add_argument("--kd-bounds", type=float, nargs=2, default=BOUNDS[2])
    parser.add_argument("--out", type=Path, default=PROJECT_DIR / "results",
                        help="결과 저장 폴더. 기본값은 프로젝트의 results")
    parser.add_argument("--no-show", action="store_true", help="그래프 파일만 저장")
    args = parser.parse_args()

    # 1. 전달함수와 실험 조건을 읽습니다.
    settings = {"plant": {"num": NUM, "den": DEN, "delay": DELAY_S},
                "pid": INITIAL_PID, "sim": SIMULATION, "objective": OBJECTIVE}
    try:
        if args.config:
            settings = json.loads(args.config.read_text(encoding="utf-8-sig"))
        if args.objective:
            settings["objective"] = args.objective
        config = validate_config(settings)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(f"입력 설정을 확인하세요. {exc}")
    print("전달함수 입력 확인 (분모 최고차항을 1로 환산)", flush=True)
    print(f"분자 = {config['plant']['num']}")
    print(f"분모 = {config['plant']['den']}")
    print(f"시간지연 = {config['plant']['delay']:g}초")
    print("데이터 생성 → GP 학습 → PID 탐색 → 새 검증 데이터 평가", flush=True)

    # 2. 미분·적분으로 응답과 비용을 계산하고, GP로 다음 PID 후보를 고릅니다.
    try:
        result = optimize(config, bounds=[args.kp_bounds, args.ki_bounds, args.kd_bounds],
                          budget=args.budget, seed=args.seed)
    except ValueError as exc:
        parser.error(f"최적화 설정을 확인하세요. {exc}")
    if not result["feasible_found"]:
        parser.exit(1, "이번 실행에서 안정한 PID를 찾지 못했습니다. 전달함수와 탐색 범위를 확인하세요.\n"
                       "이번 결과는 저장되지 않았습니다. 기존 results 파일은 이전 실행 결과입니다.\n")

    # 3. 선택한 PID의 실제 시뮬레이션 성능과 독립 검증 R²를 출력합니다.
    before = result["before"]["metrics"]
    after = result["after"]["metrics"]
    gains = result["config"]["pid"]
    validation = result["ml_report"]["validation"]
    print(f"\nKp = {gains['kp']:.9g}, Ki = {gains['ki']:.9g}, Kd = {gains['kd']:.9g}")
    objective = config["objective"]
    print(f"{objective} 초기 = {before['raw_cost']}, 최적화 = {after['raw_cost']:.6f}")
    if before["stable"] and before["simulation_valid"] and before["raw_cost"] > 0:
        improvement = 100 * (before["raw_cost"] - after["raw_cost"]) / before["raw_cost"]
        print(f"적분 비용 감소 = {improvement:.2f}%")
    print(f"오버슈트 = {after['overshoot_pct']:.3f}%, 마지막 표본 오차 = {after['steady_error']:.6g}")
    settling = after["settling_time"]
    print(f"2% 정착시간 = {settling if settling is not None else '관측 구간 내 미정착'}")
    r2 = validation["r2_log_cost"]
    print(f"검증 R² = {r2:.6f}" if r2 is not None else "검증 R² = 계산 불가 (표본 수 또는 분산 부족)")
    print(f"평가 대상 = log(1 + {objective}), 유효 검증 PID = {validation['n_scored']}개")
    print(f"결과 저장 폴더 = {args.out.resolve()}", flush=True)

    # 4. Python으로 응답·미적분·머신러닝·탐색 그래프 및 CSV를 생성합니다.
    export_result(config, result, args.out.resolve(), show=not args.no_show)
    print("계산과 결과 저장을 완료했습니다.")


if __name__ == "__main__":
    main()
