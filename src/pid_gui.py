"""전달함수 입력과 PID 실험을 한 화면에서 수행하는 Tkinter 프로그램."""
from copy import deepcopy
from pathlib import Path
import queue
import re
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from pid_core import DEFAULT_CONFIG, optimize, simulate, validate_config
from pid_io import build_figures, export_result
from run_pid import BOUNDS, BUDGET, DELAY_S, DEN, INITIAL_PID, NUM, OBJECTIVE, SEED, SIMULATION


def parse_coefficients(value):
    """쉼표·공백·대괄호로 입력한 실수 계수를 읽는다."""
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    parts = [part for part in re.split(r"[\s,]+", value) if part]
    if not parts:
        raise ValueError("분자와 분모에 계수를 입력하세요.")
    try:
        values = [float(part) for part in parts]
    except ValueError as exc:
        raise ValueError("계수에는 숫자를 입력하고 쉼표 또는 공백으로 구분하세요.") from exc
    if not all(np.isfinite(values)):
        raise ValueError("계수에 NaN이나 무한대를 입력할 수 없습니다.")
    return values


class _Cancelled(Exception):
    pass


class PIDApp:
    def __init__(self, root):
        self.root = root
        self.root.title("PID Lab | 미적분 · 머신러닝")
        self.root.geometry("1320x880")
        self.root.minsize(1080, 760)
        self.root.configure(background="#eef2f8")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.events = queue.Queue()
        self.cancel_event = threading.Event()
        self.busy = False
        self.closed = False
        self._setting = False
        self.result = None
        self.result_config = None
        self.variables = {}
        self.input_widgets = []
        self.canvases = {}
        self.figures = {}
        self.metric_values = {}
        self.project_dir = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
                            else Path(__file__).resolve().parent.parent)
        self._style()
        self._layout()
        self.load_preset("8차")
        self.root.after(80, self._poll)

    def _style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.root.option_add("*Font", ("맑은 고딕", 10))
        style.configure("TFrame", background="#eef2f8")
        style.configure("Card.TFrame", background="white")
        style.configure("TLabel", background="white", foreground="#243247")
        style.configure("Muted.TLabel", foreground="#67758a", font=("맑은 고딕", 9))
        style.configure("Section.TLabel", font=("맑은 고딕", 11, "bold"))
        style.configure("Value.TLabel", font=("맑은 고딕", 13, "bold"), foreground="#145ca4")
        style.configure("TButton", padding=(10, 7), font=("맑은 고딕", 10))
        style.configure("Primary.TButton", background="#245fd1", foreground="white", padding=(10, 10))
        style.map("Primary.TButton", background=[("active", "#1749ab"), ("disabled", "#b7c4dc")],
                  foreground=[("disabled", "#f5f7fb")])
        style.configure("TEntry", padding=5)
        style.configure("TNotebook", background="#eef2f8", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 9), font=("맑은 고딕", 10))
        style.map("TNotebook.Tab", background=[("selected", "white")], foreground=[("selected", "#145ca4")])

    def _entry(self, parent, key, label, row, column=0, width=11):
        frame = ttk.Frame(parent, style="Card.TFrame")
        frame.grid(row=row, column=column, sticky="ew", padx=(0, 9), pady=3)
        ttk.Label(frame, text=label, style="Muted.TLabel").pack(anchor="w")
        variable = tk.StringVar()
        variable.trace_add("write", self._edited)
        self.variables[key] = variable
        entry = ttk.Entry(frame, textvariable=variable, width=width)
        entry.pack(fill="x", pady=(3, 0))
        self.input_widgets.append((entry, "normal"))
        return entry

    def _layout(self):
        header = tk.Frame(self.root, bg="#15283f", padx=24, pady=15)
        header.pack(fill="x")
        tk.Label(header, text="PID Lab", bg="#15283f", fg="white",
                 font=("맑은 고딕", 21, "bold")).pack(side="left")
        tk.Label(header, text="미분·적분과 머신러닝을 이용한 PID 최적화",
                 bg="#15283f", fg="#bdcce0", font=("맑은 고딕", 11)).pack(side="left", padx=20)
        body = ttk.Frame(self.root, padding=14)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        self.form_shell = ttk.Frame(body, style="Card.TFrame", width=342)
        self.form_shell.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.form_shell.pack_propagate(False)
        actions = ttk.Frame(self.form_shell, style="Card.TFrame", padding=(16, 10))
        actions.pack(side="bottom", fill="x")
        self.form_canvas = tk.Canvas(self.form_shell, background="white", highlightthickness=0, width=320)
        scrollbar = ttk.Scrollbar(self.form_shell, orient="vertical", command=self.form_canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.form_canvas.configure(yscrollcommand=scrollbar.set)
        self.form_canvas.pack(side="left", fill="both", expand=True)
        left = ttk.Frame(self.form_canvas, style="Card.TFrame", padding=(16, 12))
        form_window = self.form_canvas.create_window((0, 0), window=left, anchor="nw")
        left.bind("<Configure>", lambda event: self.form_canvas.configure(scrollregion=self.form_canvas.bbox("all")))
        self.form_canvas.bind("<Configure>", lambda event: self.form_canvas.itemconfigure(form_window, width=event.width))
        self.root.bind_all("<MouseWheel>", self._scroll_form, add="+")
        left.columnconfigure(0, weight=1)

        ttk.Label(left, text="전달함수 입력", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        presets = ttk.Frame(left, style="Card.TFrame")
        presets.grid(row=1, column=0, sticky="ew", pady=(8, 10))
        for name in ("5차", "8차"):
            button = ttk.Button(presets, text=f"{name} 예제", command=lambda n=name: self.load_preset(n))
            button.pack(side="left", padx=(0, 6))
            self.input_widgets.append((button, "normal"))
        self._entry(left, "num", "분자 계수 · s의 내림차순", 2, width=34)
        ttk.Label(left, text="분모 계수 · 빠진 차수는 0", style="Muted.TLabel").grid(
            row=3, column=0, sticky="w", pady=(8, 3))
        self.den_text = tk.Text(left, height=3, width=34, wrap="word", font=("Consolas", 10),
                                relief="solid", borderwidth=1, padx=7, pady=7)
        self.den_text.grid(row=4, column=0, sticky="ew")
        self.den_text.bind("<<Modified>>", self._den_edited)
        self.input_widgets.append((self.den_text, "normal"))
        self._entry(left, "delay", "시간지연 L (초) · exp(-Ls)", 5, width=34)
        ttk.Label(left, text="PID 초기값", style="Section.TLabel").grid(row=6, column=0, sticky="w", pady=(12, 4))
        gains = ttk.Frame(left, style="Card.TFrame")
        gains.grid(row=7, column=0, sticky="ew")
        for column, (key, label) in enumerate((("kp", "Kp · 비례"), ("ki", "Ki · 적분"), ("kd", "Kd · 미분"))):
            gains.columnconfigure(column, weight=1)
            self._entry(gains, key, label, 0, column, 7)
        self.settings = ttk.Notebook(left)
        self.settings.grid(row=8, column=0, sticky="ew", pady=(12, 5))
        general = ttk.Frame(self.settings, style="Card.TFrame", padding=8)
        advanced = ttk.Frame(self.settings, style="Card.TFrame", padding=8)
        self.settings.add(general, text="실험 조건")
        self.settings.add(advanced, text="탐색 범위")
        general.columnconfigure((0, 1), weight=1)
        for row, pair in enumerate(((("horizon", "시간 (초)"), ("dt", "샘플 간격 (초)")),
                                    (("budget", "총 평가 횟수"), ("seed", "난수 시드")),
                                    (("setpoint", "목표값"), ("tf", "미분 필터 Tf")))):
            for column, (key, label) in enumerate(pair):
                self._entry(general, key, label, row, column, 11)
        for row, key in enumerate(("kp", "ki", "kd")):
            self._entry(advanced, key + "_low", key.upper() + " 최소", row, 0, 11)
            self._entry(advanced, key + "_high", key.upper() + " 최대", row, 1, 11)
        objective_row = ttk.Frame(left, style="Card.TFrame")
        objective_row.grid(row=9, column=0, sticky="ew", pady=(6, 8))
        ttk.Label(objective_row, text="적분 목적함수").pack(side="left")
        objective = tk.StringVar(value=OBJECTIVE)
        objective.trace_add("write", self._edited)
        self.variables["objective"] = objective
        choice = ttk.Combobox(objective_row, values=("ITAE", "ISE"), textvariable=objective,
                              state="readonly", width=9)
        choice.pack(side="right")
        self.input_widgets.append((choice, "readonly"))
        self.simulate_button = ttk.Button(actions, text="초기 응답 계산", command=self.simulate_initial)
        self.simulate_button.pack(fill="x", pady=3)
        self.optimize_button = ttk.Button(actions, text="머신러닝 PID 최적화", style="Primary.TButton",
                                          command=self.optimize_pid)
        self.optimize_button.pack(fill="x", pady=3)
        self.cancel_button = ttk.Button(actions, text="계산 취소", state="disabled", command=self.cancel)
        self.cancel_button.pack(fill="x", pady=3)

        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        metrics = ttk.Frame(right, style="Card.TFrame", padding=(16, 12))
        metrics.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        labels = (("gains", "Kp / Ki / Kd"), ("cost", "적분 비용"), ("r2", "검증 R²"),
                  ("overshoot", "오버슈트"), ("settling", "2% 정착시간"), ("error", "마지막 표본 오차"))
        for index, (key, label) in enumerate(labels):
            cell = ttk.Frame(metrics, style="Card.TFrame")
            cell.grid(row=index // 3, column=index % 3, sticky="ew", padx=(0, 16), pady=3)
            metrics.columnconfigure(index % 3, weight=1)
            ttk.Label(cell, text=label, style="Muted.TLabel").pack(anchor="w")
            value = tk.StringVar(value="—")
            self.metric_values[key] = value
            ttk.Label(cell, textvariable=value, style="Value.TLabel").pack(anchor="w", pady=(3, 0))
        self.plot_tabs = ttk.Notebook(right)
        self.plot_tabs.grid(row=1, column=0, sticky="nsew")
        self.tab_frames = []
        for title in ("응답 비교", "미분 · 적분", "머신러닝 검증", "최적화 과정"):
            frame = ttk.Frame(self.plot_tabs, style="Card.TFrame")
            self.plot_tabs.add(frame, text=title)
            self.tab_frames.append(frame)
        footer = ttk.Frame(right, padding=(0, 10, 0, 0))
        footer.grid(row=2, column=0, sticky="ew")
        self.save_button = ttk.Button(footer, text="그래프 · CSV 결과 저장", command=self.save_results, state="disabled")
        self.save_button.pack(side="right")
        self.progress = ttk.Progressbar(footer, mode="determinate", length=220)
        self.progress.pack(side="left", padx=(0, 10))
        self.progress_text = tk.StringVar(value="입력 준비")
        ttk.Label(footer, textvariable=self.progress_text, background="#eef2f8").pack(side="left")
        self.status = tk.StringVar(value="전달함수를 입력하고 초기 응답 계산 또는 머신러닝 PID 최적화를 누르세요.")
        tk.Label(self.root, textvariable=self.status, anchor="w", bg="#dfe7f2", fg="#33465f",
                 padx=18, pady=9, font=("맑은 고딕", 9), wraplength=1250).pack(fill="x")
        self._clear_plots()

    def _scroll_form(self, event):
        widget = event.widget
        while widget is not None:
            if widget is self.form_shell:
                self.form_canvas.yview_scroll(-int(event.delta / 120), "units")
                return "break"
            widget = getattr(widget, "master", None)

    def _clear_plots(self):
        for figure in self.figures.values():
            figure.clear()
        self.figures.clear()
        self.canvases.clear()
        messages = ("초기 응답 계산 또는 최적화를 실행하면 응답이 표시됩니다.",
                    "최적화 후 오차 적분과 P·I·D 기여도를 확인합니다.",
                    "학습에 쓰지 않은 PID 조합의 예측값과 실제값을 비교합니다.",
                    "최적화가 진행되며 평가한 PID의 적분 비용을 확인합니다.")
        for frame, message in zip(self.tab_frames, messages):
            for widget in frame.winfo_children():
                widget.destroy()
            ttk.Label(frame, text=message, foreground="#718096").place(relx=0.5, rely=0.5, anchor="center")

    def _edited(self, *_):
        if self._setting or self.busy:
            return
        if self.result is not None or self.figures:
            self.result = self.result_config = None
            self.save_button.configure(state="disabled")
            self._clear_plots()
            for value in self.metric_values.values():
                value.set("—")
        self.progress["value"] = 0
        self.progress_text.set("입력 변경")
        self.status.set("입력값이 변경되었습니다. 계산 버튼을 눌러 새 조건의 결과를 확인하세요.")

    def _den_edited(self, _event=None):
        if self.den_text.edit_modified():
            self.den_text.edit_modified(False)
            self._edited()

    def load_preset(self, name):
        if self.busy:
            return
        config = deepcopy(DEFAULT_CONFIG) if name == "5차" else {
            "plant": {"num": NUM, "den": DEN, "delay": DELAY_S},
            "pid": INITIAL_PID, "sim": SIMULATION, "objective": OBJECTIVE}
        self._edited()
        self._setting = True
        values = {"num": ", ".join(map(str, config["plant"]["num"])), "delay": config["plant"]["delay"],
                  **config["pid"], **config["sim"], "objective": config["objective"], "budget": BUDGET, "seed": SEED}
        for key, value in values.items():
            self.variables[key].set(str(value))
        for key, bounds in zip(("kp", "ki", "kd"), BOUNDS):
            self.variables[key + "_low"].set(str(bounds[0]))
            self.variables[key + "_high"].set(str(bounds[1]))
        self.den_text.delete("1.0", "end")
        self.den_text.insert("1.0", ", ".join(map(str, config["plant"]["den"])))
        self.den_text.edit_modified(False)
        self._setting = False
        self.progress_text.set(name + " 예제")
        self.status.set(name + " 전달함수를 불러왔습니다. 계수와 시간지연을 바꿔 실험할 수 있습니다.")

    def read_config(self):
        try:
            settings = {
                "plant": {"num": parse_coefficients(self.variables["num"].get()),
                          "den": parse_coefficients(self.den_text.get("1.0", "end")),
                          "delay": float(self.variables["delay"].get())},
                "pid": {key: float(self.variables[key].get()) for key in ("kp", "ki", "kd", "tf")},
                "sim": {key: float(self.variables[key].get()) for key in ("dt", "horizon", "setpoint")},
                "objective": self.variables["objective"].get(),
            }
            return validate_config(settings)
        except ValueError as exc:
            raise ValueError("입력한 계수·숫자·시간 조건을 확인하세요.\n" + str(exc)) from exc

    def _set_busy(self, value):
        self.busy = value
        for widget, normal_state in self.input_widgets:
            widget.configure(state="disabled" if value else normal_state)
        for button in (self.simulate_button, self.optimize_button):
            button.configure(state="disabled" if value else "normal")
        self.cancel_button.configure(state="normal" if value else "disabled")
        self.save_button.configure(state="normal" if self.result is not None and not value else "disabled")

    def simulate_initial(self):
        self._start(False)

    def optimize_pid(self):
        self._start(True)

    def _start(self, learning):
        if self.busy:
            return
        try:
            config = self.read_config()
            bounds = [[float(self.variables[key + "_low"].get()), float(self.variables[key + "_high"].get())]
                      for key in ("kp", "ki", "kd")]
            budget = int(self.variables["budget"].get())
            seed = int(self.variables["seed"].get())
            if learning:
                from pid_ml import _validated_options
                _validated_options(config, bounds, seed, budget)
        except (ValueError, OverflowError) as exc:
            messagebox.showerror("입력 확인", str(exc), parent=self.root)
            return
        self._edited()
        self.cancel_event.clear()
        self._set_busy(True)
        self.progress.configure(maximum=budget if learning else 1, value=0)
        self.progress_text.set("계산 시작")
        self.status.set("새 조건으로 데이터를 생성하고 계산 중입니다.")

        def progress(item):
            if self.cancel_event.is_set():
                raise _Cancelled()
            self.events.put(("progress", item))

        def worker():
            try:
                result = (optimize(config, bounds=bounds, seed=seed, budget=budget, progress=progress)
                          if learning else simulate(config))
                if self.cancel_event.is_set():
                    raise _Cancelled()
                if learning and not result["feasible_found"]:
                    raise ValueError("설정한 범위에서 안정한 PID를 찾지 못했습니다. 전달함수와 탐색 범위를 확인하세요.")
                self.events.put(("complete", (config, result, learning)))
            except _Cancelled:
                self.events.put(("cancelled", None))
            except Exception as exc:
                self.events.put(("error", str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def cancel(self):
        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self.status.set("현재 계산이 정리되는 대로 취소합니다.")

    def _poll(self):
        if self.closed:
            return
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "progress":
                    self.progress["value"] = payload["iteration"]
                    phase = {"sampling": "초기 데이터 생성", "training": "GP 학습",
                             "optimizing": "PID 후보 평가", "validation": "독립 검증"}.get(payload["phase"], "계산")
                    self.progress_text.set(f"{phase}  {payload['iteration']}/{int(self.progress['maximum'])}")
                elif kind == "complete":
                    self._complete(*payload)
                elif kind == "cancelled":
                    self._set_busy(False)
                    self.progress_text.set("취소됨")
                    self.status.set("계산을 취소했습니다. 조건을 수정하고 다시 실행할 수 있습니다.")
                elif kind == "error":
                    self._set_busy(False)
                    self.progress_text.set("계산 실패")
                    self.status.set(payload)
                    messagebox.showerror("계산 확인", payload, parent=self.root)
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    def _attach(self, index, figure):
        frame = self.tab_frames[index]
        for widget in frame.winfo_children():
            widget.destroy()
        canvas = FigureCanvasTkAgg(figure, master=frame)
        toolbar = NavigationToolbar2Tk(canvas, frame, pack_toolbar=False)
        toolbar.pack(side="bottom", fill="x")
        canvas.get_tk_widget().pack(side="top", fill="both", expand=True)
        canvas.draw_idle()
        self.canvases[index] = canvas
        self.figures[index] = figure

    def _complete(self, config, result, learning):
        self._clear_plots()
        self.result_config = config
        try:
            if learning:
                for index, (_, figure) in enumerate(build_figures(result)):
                    self._attach(index, figure)
                self.result = result
                response = result["after"]
                validation = result["ml_report"]["validation"]
                r2 = validation["r2_log_cost"]
                self.metric_values["r2"].set("계산 불가" if r2 is None else f"{r2:.6f}")
                self.status.set(f"최적화 완료 · 검증 PID {validation['n_scored']}개 · R²는 log(1 + {config['objective']}) 예측 성능입니다.")
            else:
                response = result
                figure = Figure(figsize=(9, 6), layout="constrained")
                axes = figure.subplots(2, 1, sharex=True)
                axes[0].plot(result["t"], result["y"], color="#245fd1", label="Initial PID")
                axes[0].axhline(config["sim"]["setpoint"], linestyle="--", color="#64748b", label="Setpoint")
                axes[0].set(title="Initial PID response", ylabel="Output y(t)")
                axes[0].legend()
                axes[1].plot(result["t"], result["u"], color="#245fd1")
                axes[1].set(xlabel="Time (s)", ylabel="Control input u(t)")
                for axis in axes:
                    axis.grid(alpha=0.25)
                self._attach(0, figure)
                self.metric_values["r2"].set("최적화 후 표시")
                self.status.set("초기 응답 계산 완료. 머신러닝 PID 최적화를 누르면 성능 개선과 검증 R²를 확인할 수 있습니다.")
            metrics = response["metrics"]
            pid = response["config"]["pid"]
            self.metric_values["gains"].set(f"{pid['kp']:.4g} / {pid['ki']:.4g} / {pid['kd']:.4g}")
            cost = metrics["raw_cost"]
            self.metric_values["cost"].set("발산" if cost is None else f"{config['objective']} {cost:.5g}")
            overshoot = metrics["overshoot_pct"]
            self.metric_values["overshoot"].set("—" if overshoot is None else f"{overshoot:.3f}%")
            settling = metrics["settling_time"]
            self.metric_values["settling"].set("구간 내 미정착" if settling is None else f"{settling:.3f} s")
            error = metrics["steady_error"]
            self.metric_values["error"].set("—" if error is None else f"{error:.4g}")
            if not metrics["stable"] or not metrics["simulation_valid"]:
                self.status.set("초기 PID 응답이 불안정하거나 발산했습니다. 초기값 또는 탐색 조건을 바꾸고 최적화하세요.")
            self.progress["value"] = self.progress["maximum"]
            self.progress_text.set("최적화 완료" if learning else "초기 계산 완료")
            self.plot_tabs.select(0)
        except Exception as exc:
            self.result = None
            self.status.set("그래프를 표시하지 못했습니다. " + str(exc))
            messagebox.showerror("그래프 확인", str(exc), parent=self.root)
        finally:
            self._set_busy(False)

    def save_results(self):
        if self.result is None or self.busy:
            return
        folder = filedialog.askdirectory(parent=self.root, title="그래프와 CSV를 저장할 폴더 선택",
                                          initialdir=str(self.project_dir))
        if not folder:
            return
        try:
            export_result(self.result_config, self.result, folder, show=False)
            self.status.set("그래프 4개와 CSV·JSON 결과를 저장했습니다. " + folder)
        except Exception as exc:
            messagebox.showerror("저장 확인", str(exc), parent=self.root)

    def close(self):
        self.closed = True
        self.cancel_event.set()
        self.root.destroy()


def main():
    root = tk.Tk()
    PIDApp(root)
    root.mainloop()


if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()
    main()
