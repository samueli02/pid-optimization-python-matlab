# 미분·적분과 머신러닝을 이용한 PID 최적화

화면에서 전달함수를 입력하고 버튼을 눌러 PID를 최적화하는 Python 데스크톱 프로그램이다. 가우시안 프로세스(GP)가 추천한 PID를 실제 시뮬레이션으로 평가하고, 프로그램 안에서 최적화 전후 응답, 미적분 계산, 머신러닝 검증 R², 탐색 과정을 확인한다.

GitHub 프로젝트 주소는 다음과 같다. [프로젝트 저장소](https://github.com/samueli02/pid-optimization-python-matlab)

이전 버전의 코드·실험 결과·과제 초안은 GitHub의 `legacy/`에 원본 그대로 보관한다. 현재 실행 방법과 결과는 이 README와 최상위 `src/`, `data/`, `results/`를 따른다.

**실행 방법**

Windows 실행 파일 묶음은 전체 압축을 푼 뒤 `PID_Lab.exe`를 더블클릭한다. 필요한 Python 런타임과 계산 패키지가 실행 파일에 포함되어 있다.

GitHub에서 `Code → Download ZIP`으로 받아 전체 압축을 풀거나, 저장소의 `PID_Lab.exe`를 다운로드해 실행할 수 있다. 실행 파일은 Windows 64비트용이다.

소스코드로 실행할 때는 Python 3.12를 설치하고 `실행.cmd`를 더블클릭한다. 실행 파일이 있으면 그 파일을 열고, 소스만 있으면 프로젝트 안에 `.venv`를 만들어 패키지를 설치한 뒤 프로그램 창을 연다. 소스의 첫 설치에는 인터넷 연결이 필요하다. 실행 스크립트는 Python 3.12 또는 3.13을 사용한다.

프로그램 왼쪽에서 분자·분모·시간지연을 입력하고 `머신러닝 PID 최적화`를 누른다. 결과가 나오면 오른쪽 탭에서 응답·미적분·R²·탐색 그래프를 확인한다. `결과 저장` 버튼으로 PNG·CSV·JSON을 저장할 폴더를 선택한다. `src`의 Python 파일은 함께 둔다.

직접 실행할 때는 프로젝트 폴더에서 다음 명령을 사용한다. Windows와 Linux 모두 해당 Python 환경에서 실행할 수 있다.

```bash
python -m pip install -r requirements.txt
python src/pid_gui.py
```

명령행에서 바로 계산하여 PNG·CSV·JSON을 저장하려면 다음과 같이 실행한다.

```bash
python src/run_pid.py --no-show
```

Windows 실행 파일을 다시 만들려면 터미널에서 `실행.cmd --help`로 Python 실행 환경을 준비한 후 `build_windows.cmd`를 실행한다. PyInstaller 6.22.3으로 소스와 필요한 런타임을 묶는다. Windows 실행 파일은 Windows에서 빌드한다. [PyInstaller 빌드 문서](https://pyinstaller.org/en/stable/usage.html)

**전달함수와 실험 조건 변경**

프로그램의 분자·분모·시간지연 입력란에 값을 넣는다. 분자와 분모의 계수는 쉼표 또는 공백으로 구분하며 s의 높은 차수부터 적는다. 빠진 차수는 0으로 채운다. 예를 들어 s²+2는 `1, 0, 2`이다. 소스 실행의 초기 기본값과 명령행 입력은 `src/run_pid.py` 맨 위의 세 변수를 수정해 설정할 수 있다. 소스 변경을 EXE에 반영하려면 다시 빌드한다. 화면에서 입력값만 바꾸는 경우에는 빌드가 필요 없다.

```python
NUM = [-40, 100]
DEN = [0.008, 0.49496, 5.13676, 22.2008576, 142.762248,
       241.20472, 523.7, 596.2, 100]
DELAY_S = 0.3
```

기본 예제는 다음 8차 모델이다. `DELAY_S = 0.3`은 exp(-0.3s)를 뜻한다.

\[
G(s)=\frac{100(1-0.4s)e^{-0.3s}}{(5s+1)(0.8s+1)(0.1s+1)(0.02s+1)(s^2+0.12s+4)(s^2+0.3s+25)}
\]

`INITIAL_PID`는 비교할 초기 PID, `SIMULATION`은 샘플 간격·실험 시간·목표값이다. `OBJECTIVE`는 `ITAE` 또는 `ISE`, `BOUNDS`는 세 PID의 탐색 범위, `BUDGET`은 검증을 포함한 총 평가 횟수, `SEED`는 난수 시드다.

`data/example_8th_order.json`과 `data/example_5th_order.json`은 모델·실험 조건 입력 예시다. 명령행에서 JSON을 지정하면 해당 파일의 조건을 사용한다. 이번 실행에 적용한 설정은 GUI에서 선택한 저장 폴더의 `input_config.json`에 저장하며, 명령행의 기본 저장 위치는 `results/input_config.json`이다.

```bash
python src/run_pid.py --config data/example_5th_order.json --objective ISE --no-show
python src/run_pid.py --budget 240 --seed 7 --out results/experiment_2 --no-show
```

지원 입력은 분자 차수가 분모 차수보다 작은 1~12차 모델이다. 이득은 비음수이며 초기 PID가 탐색 범위 안에 있어야 한다. 시간지연은 샘플 수로 반올림하며 최대 240샘플이다. 샘플 간격은 0.0001~1초, 실험 시간은 최대 600초, 전체 구간 수는 최대 50,000이다. 안정한 PID를 찾지 못하면 실패 메시지를 출력한다.

**미분·적분과 머신러닝의 역할**

오차 e(t)=r(t)-y(t)에 대해 PID는 다음 식을 사용한다.

\[
u(t)=K_pe(t)+K_i\int_0^t e(\tau)d\tau+K_d\frac{de(t)}{dt}
\]

코드는 적분항을 사다리꼴 공식으로 누적하고, 미분항을 후진 차분과 저역통과 필터로 계산한다. 초기 적분·미분 상태는 0이다. 응답의 성능은 같은 사다리꼴 적분으로 계산한 목적함수로 평가한다.

\[
J_{ITAE}=\int_0^T t|e(t)|dt,\qquad J_{ISE}=\int_0^T e(t)^2dt
\]

플랜트는 상태공간으로 변환한 뒤 ZOH로 이산화한다. 각 샘플 구간에서 제어입력은 일정하다. 안정성은 PID와 지연을 포함한 이산 폐루프 행렬의 고유값 크기로 확인한다. [SciPy 이산화 문서](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.cont2discrete.html)

여러 PID의 시뮬레이션으로 데이터를 만든다. GP는 안정·유효 표본의 log(1+J)를 학습하고, 안정성 예측을 함께 고려한 기대개선으로 다음 후보를 선택한다. 후보는 시뮬레이션으로 재평가하며 더 작은 실제 비용을 갖는 PID를 채택한다. Matérn 커널의 설정은 고정하고 관측 데이터로 GP의 예측 분포를 학습한다. [가우시안 프로세스 문서](https://scikit-learn.org/stable/modules/gaussian_process.html)

마지막 GP를 고정한 후 최선 PID 주변에서 새 검증 표본을 만든다. 이 표본은 학습·후보 선택·최종 PID 선택에 사용하지 않는다. 검증 목표값 z=log(1+J)에 대해 R²=1−Σ(z−예측값)²/Σ(z−평균값)²를 계산한다. 점수가 1에 가까울수록 해당 검증 표본의 예측이 정확하며 음수도 가능하다. 유효 표본이 부족하거나 실제값의 분산이 거의 없으면 계산 불가로 표시한다. [R² 정의](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.r2_score.html)

R²의 해석 범위는 최선 PID 주변의 검증 표본이다. 제어 성능은 적분 비용·오버슈트·정착시간·마지막 표본 오차를 함께 확인한다. 입력 모델의 수치 실험이며, 실제 장비의 잡음·포화는 포함하지 않는다. 제한된 탐색 예산의 결과이므로 전역 최적해 보장은 없다.

**코드와 결과 파일**

| 파일 | 역할 |
|---|---|
| `src/pid_gui.py` | 입력창·버튼·그래프 탭·진행 상태를 제공하는 데스크톱 화면 |
| `src/run_pid.py` | 전달함수·조건 입력과 전체 실행 |
| `src/pid_core.py` | PID의 차분·적분, 플랜트 응답, 적분 비용, 안정성 계산 |
| `src/pid_ml.py` | 데이터 생성, GP 학습, 기대개선 탐색, 홀드아웃 검증 |
| `src/pid_io.py` | CSV·JSON 저장과 네 그래프 생성 |
| `results/01_response.png` | 초기·최적화 PID의 출력과 제어입력 |
| `results/02_calculus.png` | 오차, 누적 적분 비용, P·I·D 기여도 |
| `results/03_ml_validation.png` | 검증용 실제 로그비용과 GP 예측값, R² |
| `results/04_optimization.png` | 안정한 학습 후보의 비용과 지금까지의 최소 비용 |
| `results/metrics.json` | 전후 성능, PID, R²와 실험 조건 요약 |
| `results/dataset.csv` | 시뮬레이션으로 생성한 학습·검증 데이터 |
| `results/surrogate_predictions.csv` | 검증용 실제값·예측값·예측 표준편차 |
| `results/response_initial.csv`, `response_optimized.csv` | 시간·출력·제어입력·오차 |

**기본 실행 결과와 해석**

동봉한 `results/metrics.json`의 8차 모델 결과다. 지연 0.3초, 샘플 간격 0.01초, 관측 30초, 목표값 1, 평가 180회, 시드 42를 사용했다.

| 지표 | 초기 PID | 최적화 PID |
|---|---:|---:|
| Kp | 0.1 | 1.965880025 |
| Ki | 0.05 | 0.369732120 |
| Kd | 0.02 | 0.113340146 |
| ITAE | 192.944100 | 7.474165 |
| 오버슈트 | 0% | 11.730366% |
| 2% 정착시간 | 관측 구간 내 미정착 | 12.71초 |
| 마지막 표본 절대 오차 | 0.200069 | 0.000059333 |

ITAE는 약 96.13% 감소했다. 초기 응답보다 목표값에 빠르게 도달하면서 오버슈트와 제어입력 크기가 증가했다. 유효 검증 PID 24개의 로그비용 R²는 0.909920이다. 정착시간은 30초 관측 구간의 마지막 2% 범위 이탈을 기준으로 계산한다. 마지막 표본 오차의 평가 시점은 30초다.

**AI 활용과 제출 준비**

ChatGPT Codex를 이용해 초기 코드 작성, 미분·적분 및 GP 코드 설명, Python 단독 실행 구성, 그래프 구현과 실행 검증을 보조했다. 제출자는 모델·실험 조건의 선택 이유, PID 계산식, 학습과 검증의 차이, 결과의 개선과 한계를 직접 확인하고 설명해야 한다. 위 공식 라이브러리 문서를 참고했으며, 입력·학습 데이터는 지정한 전달함수에서 생성한 시뮬레이션 데이터다.

이 폴더에는 실행 코드, 입력 예시, README와 결과 그래프·데이터가 들어 있다. 안내문에 따른 최종 제출에는 계획서 PDF, 발표자료 PDF, 실행 시연을 포함한 5분±1분 영상, 발표 대본 또는 자막이 추가로 필요하다. 최종 ZIP 이름은 `TP_학번_이름.zip`이며 `.venv`는 제외한다. 제출 마감은 2026년 12월 13일 23시 59분이다.
