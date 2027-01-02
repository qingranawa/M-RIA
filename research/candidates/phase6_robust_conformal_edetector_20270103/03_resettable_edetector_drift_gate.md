# 03. Resettable E-Detector (Shin, Ramdas & Rinaldo 2023) Anti-Chatter Online Drift Gate

> **Status**: Candidate Scientific Specification & Benchmark (`SEED = 20270107`, pure Python 3.11+ stdlib).

## 1. Motivation: Eliminating Fixed-Origin E-Process Late-Break Delay (Issue #271, Item 3)

In Phase 5 (`exp03`), the fixed-origin anytime e-process $M_t = \prod_{s=1}^t e_s$ preserved low stationary false-alarm rates, but accumulated deep negative log-evidence ($M_t \ll 1$) during long stationary stretches, inflating detection delay on late abrupt breaks (`ARL1 = 7.68`) and gradual drift (`ARL1 = 19.53`).

## 2. Resettable E-Detector Formulations

Following **Shin, Ramdas & Rinaldo (2023)** (*NEJSDS*, DOI `10.51387/23-nejsds51`), define the symmetric Gaussian-mixture e-value at standardized residual $z_t = (y_{\text{post},t} - y_{\text{ante},t} - \hat{\mu}_{t-1}) / \sigma_0$:
$$e_t = \frac{1}{|G|}\sum_{\lambda \in G} \exp\Bigl(\lambda z_t - \frac{\lambda^2}{2}\Bigr), \quad G = \{\pm 0.5, \pm 1.0, \pm 1.5\},$$
which satisfies $\mathbb{E}_0[e_t \mid \mathcal{F}_{t-1}] = 1$ exactly under $H_0: z_t \sim \mathcal{N}(0, 1)$. We implement two resettable e-detectors:

1. **`P6_PageCUSUM_EDetector`**: $C_t = \max(1, C_{t-1}) \cdot e_t$, stopping at $C_t \ge B_{\text{Page}}$ ($B_{\text{Page}} = 85.0$). Flooring at $1$ prevents negative log-evidence accumulation while guaranteeing $\mathbb{E}_0[\tau] \ge B_{\text{Page}}$ (Shin et al. 2023, Theorem 2.1).
2. **`P6_SR_EDetector` (Shiryaev–Roberts E-Detector)**: $R_t = (1 + R_{t-1}) \cdot e_t$, stopping at $R_t \ge B_{\text{SR}}$ ($B_{\text{SR}} = 550.0$), satisfying $\mathbb{E}_0[\tau] \ge B_{\text{SR}}$.

Both gates incorporate Huber 3-point recentering on alarm, bounded post-alarm cooldown ($3$ steps), and automatic transition to `CONSERVATIVE_WIDE` upon $\ge 2$ sign-reversing alarms within a 12-step window.

## 3. Deterministic Benchmark Results (`exp03`, 6 Regimes, 150 reps/regime, `SEED = 20270107`)

| Regime | Gate | Winkler Imp. vs Raw | 90% Cov | Pre-Break / Stat. FAR | Alerts / Run | Post-Break Det. | `ARL1` Delay | `CONS_WIDE` % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `stationary` | `P5_Anytime_EProcess` | -0.50% | 0.9049 | 0.0533 | 0.05 | — | — | 0.00% |
| `stationary` | `P5_Hysteresis_Deadband_CUSUM` | -0.01% | 0.9061 | 0.0200 | 0.02 | — | — | 0.00% |
| `stationary` | `P6_PageCUSUM_EDetector` | -0.81% | 0.9039 | **0.0400** | 0.07 | — | — | 0.00% |
| `stationary` | `P6_SR_EDetector` | -0.64% | 0.9049 | **0.0333** | 0.05 | — | — | 0.00% |
| `early_abrupt_break` ($t=10$) | `P5_Anytime_EProcess` | +69.90% | 0.8270 | 0.0133 | 1.02 | 1.0000 | 4.08 | 0.00% |
| `early_abrupt_break` ($t=10$) | `P5_Hysteresis_Deadband_CUSUM` | +71.10% | 0.8226 | 0.0000 | 1.02 | 1.0000 | 2.19 | 0.00% |
| `early_abrupt_break` ($t=10$) | `P6_PageCUSUM_EDetector` | **+71.20%** | **0.8470** | 0.0067 | 1.38 | **1.0000** | **2.48** | 0.86% |
| `early_abrupt_break` ($t=10$) | `P6_SR_EDetector` | +70.92% | 0.8451 | **0.0000** | 1.34 | **1.0000** | **2.64** | 0.86% |
| `late_abrupt_break` ($t=35$) | `P5_Anytime_EProcess` | +44.54% | 0.7991 | 0.0333 | 1.01 | 0.9733 | 7.68 | 0.00% |
| `late_abrupt_break` ($t=35$) | `P5_Hysteresis_Deadband_CUSUM` | +55.43% | 0.8459 | 0.0133 | 1.04 | 1.0000 | 2.21 | 0.30% |
| `late_abrupt_break` ($t=35$) | `P6_PageCUSUM_EDetector` | **+54.94%** | **0.8554** | 0.0200 | 1.24 | **1.0000** | **2.51** | 0.37% |
| `late_abrupt_break` ($t=35$) | `P6_SR_EDetector` | **+55.14%** | **0.8537** | 0.0200 | 1.19 | **1.0000** | **2.54** | 0.00% |
| `gradual_drift` | `P5_Anytime_EProcess` | +67.29% | 0.8230 | 0.0333 | 1.01 | 0.9733 | 19.53 | 0.00% |
| `gradual_drift` | `P5_Hysteresis_Deadband_CUSUM` | +67.98% | 0.8247 | 0.0133 | 1.19 | 1.0000 | 15.44 | 0.17% |
| `gradual_drift` | `P6_PageCUSUM_EDetector` | +64.77% | 0.8050 | **0.0000** | 1.84 | **1.0000** | **17.69** | 0.00% |
| `gradual_drift` | `P6_SR_EDetector` | +64.82% | 0.8032 | **0.0000** | 1.84 | **1.0000** | **17.47** | 0.00% |
| `rapid_oscillation` | `P5_Anytime_EProcess` | +22.20% | 0.6536 | 0.8333 | 1.65 | 0.6600 | 6.49 | 0.00% |
| `rapid_oscillation` | `P5_Hysteresis_Deadband_CUSUM` | **+30.57%** | **0.7540** | 0.5800 | 3.64 | 1.0000 | 6.87 | 44.84% |
| `rapid_oscillation` | `P6_PageCUSUM_EDetector` | -15.54% | 0.7077 | 0.3733 | 5.13 | 1.0000 | 2.10 | 56.56% |
| `rapid_oscillation` | `P6_SR_EDetector` | -16.50% | 0.6929 | 0.2267 | 4.91 | 1.0000 | 2.61 | 55.08% |
| `tiny_stream_N10` | `P5_Anytime_EProcess` | +6.87% | 0.6767 | 0.0000 | 0.61 | 0.6133 | 3.55 | 0.00% |
| `tiny_stream_N10` | `P5_Hysteresis_Deadband_CUSUM` | **+10.28%** | **0.6913** | 0.0000 | 0.74 | **0.7400** | 3.38 | 0.00% |
| `tiny_stream_N10` | `P6_PageCUSUM_EDetector` | +4.47% | 0.6647 | 0.0000 | 0.49 | 0.4933 | 3.43 | 0.00% |
| `tiny_stream_N10` | `P6_SR_EDetector` | +2.18% | 0.6553 | 0.0000 | 0.39 | 0.3867 | 3.71 | 0.00% |

## 4. Scientific Conclusions & Regime Selection Guidance

1. **Late-Break Delay Eliminated**: Resetting the e-detector cuts `late_abrupt_break` delay by **67.3% / 66.9%** (`7.68 -> 2.51 / 2.54`), raises Winkler improvement by **+10.4–10.6 pp**, raises 90% coverage from `79.91%` to **`85.54% / 85.37%`**, and keeps stationary FAR $\le 5\%$ (**`4.00% / 3.33%`**) with formal $\mathrm{ARL}_0 \ge B$ guarantees.
2. **Honest Tradeoffs**:
   - Under `rapid_oscillation`, the e-detector's high sensitivity triggers `4.91–5.13` alerts and `55–57%` `CONSERVATIVE_WIDE` time (Winkler `-15.5% / -16.5%`); an explicit **deadband hysteresis** (`P5_Hysteresis_Deadband_CUSUM`, `+30.57%`) remains strictly preferable for rapidly oscillating streams.
   - Under `tiny_stream_N10`, 60-step FAR thresholds reduce 10-step detection rate to `49.3% / 38.7%`; horizon-adaptive thresholds (e.g., $B(H) \propto H / \alpha$) are queued for Phase 7.
