## Results

### flask: older commits predict newer ones

Training: 1104 commits. Test: 501 commits, 24 bug-introducing (4.8%).

| Model | PR-AUC (95% interval) | ROC-AUC | Precision | Recall | F1 | FPR | Brier |
|---|---|---|---|---|---|---|---|
| Baseline: training prevalence | 0.048 (0.030 to 0.068) | 0.500 | 0.00 | 0.00 | 0.00 | 0.00 | 0.047 |
| Baseline: lines changed | 0.112 (0.062 to 0.233) | 0.717 | 0.07 | 0.79 | 0.14 | 0.50 | n/a |
| Baseline: rule score (3 of 6 factors) | 0.142 (0.045 to 0.306) | 0.566 | 0.08 | 0.21 | 0.11 | 0.13 | n/a |
| Logistic regression | 0.201 (0.094 to 0.371) | 0.737 | 0.05 | 0.92 | 0.10 | 0.84 | 0.045 |
| Random forest | 0.142 (0.073 to 0.300) | 0.707 | 0.05 | 0.83 | 0.09 | 0.79 | 0.047 |
| Gradient boosting | 0.145 (0.078 to 0.291) | 0.717 | 0.06 | 0.83 | 0.11 | 0.65 | 0.045 |
| XGBoost | 0.146 (0.078 to 0.268) | 0.731 | 0.06 | 0.83 | 0.12 | 0.61 | 0.045 |

PR-AUC difference from the lines-changed baseline (positive is better):

- Baseline: rule score (3 of 6 factors): -0.054 to +0.147 (not distinguishable)
- Logistic regression: +0.014 to +0.183 (better)
- Random forest: -0.033 to +0.137 (not distinguishable)
- Gradient boosting: -0.048 to +0.130 (not distinguishable)
- XGBoost: -0.054 to +0.114 (not distinguishable)

Calibration of logistic regression on flask:

| Fifth of test commits | Mean predicted | Observed rate |
|---|---|---|
| 1 | 0.012 | 0.020 |
| 2 | 0.022 | 0.010 |
| 3 | 0.034 | 0.040 |
| 4 | 0.060 | 0.040 |
| 5 | 0.203 | 0.130 |

### requests: older commits predict newer ones

Training: 1472 commits. Test: 669 commits, 40 bug-introducing (6.0%).

| Model | PR-AUC (95% interval) | ROC-AUC | Precision | Recall | F1 | FPR | Brier |
|---|---|---|---|---|---|---|---|
| Baseline: training prevalence | 0.060 (0.042 to 0.079) | 0.500 | 0.00 | 0.00 | 0.00 | 0.00 | 0.064 |
| Baseline: lines changed | 0.113 (0.070 to 0.200) | 0.651 | 0.08 | 0.90 | 0.14 | 0.68 | n/a |
| Baseline: rule score (3 of 6 factors) | 0.113 (0.060 to 0.197) | 0.588 | 0.08 | 0.25 | 0.12 | 0.18 | n/a |
| Logistic regression | 0.112 (0.073 to 0.187) | 0.690 | 0.19 | 0.07 | 0.11 | 0.02 | 0.058 |
| Random forest | 0.114 (0.073 to 0.187) | 0.661 | 0.12 | 0.07 | 0.09 | 0.03 | 0.059 |
| Gradient boosting | 0.093 (0.058 to 0.174) | 0.572 | 0.17 | 0.03 | 0.04 | 0.01 | 0.059 |
| XGBoost | 0.113 (0.071 to 0.196) | 0.642 | 0.26 | 0.15 | 0.19 | 0.03 | 0.057 |

PR-AUC difference from the lines-changed baseline (positive is better):

- Baseline: rule score (3 of 6 factors): -0.059 to +0.049 (not distinguishable)
- Logistic regression: -0.057 to +0.051 (not distinguishable)
- Random forest: -0.055 to +0.045 (not distinguishable)
- Gradient boosting: -0.107 to +0.052 (not distinguishable)
- XGBoost: -0.084 to +0.074 (not distinguishable)

Calibration of logistic regression on requests:

| Fifth of test commits | Mean predicted | Observed rate |
|---|---|---|
| 1 | 0.029 | 0.015 |
| 2 | 0.051 | 0.015 |
| 3 | 0.074 | 0.090 |
| 4 | 0.108 | 0.067 |
| 5 | 0.193 | 0.113 |

### Trained on flask, tested on requests

Training: 1667 commits. Test: 2227 commits, 267 bug-introducing (12.0%).

| Model | PR-AUC (95% interval) | ROC-AUC | Precision | Recall | F1 | FPR | Brier |
|---|---|---|---|---|---|---|---|
| Baseline: training prevalence | 0.120 (0.106 to 0.134) | 0.500 | 0.00 | 0.00 | 0.00 | 0.00 | 0.108 |
| Baseline: lines changed | 0.186 (0.158 to 0.226) | 0.639 | 0.22 | 0.21 | 0.22 | 0.10 | n/a |
| Baseline: rule score (3 of 6 factors) | 0.179 (0.149 to 0.217) | 0.602 | 0.67 | 0.01 | 0.01 | 0.00 | n/a |
| Logistic regression | 0.182 (0.155 to 0.220) | 0.639 | 0.22 | 0.15 | 0.18 | 0.07 | 0.112 |
| Random forest | 0.175 (0.149 to 0.211) | 0.617 | 0.20 | 0.36 | 0.25 | 0.20 | 0.108 |
| Gradient boosting | 0.170 (0.142 to 0.204) | 0.595 | 0.15 | 0.64 | 0.24 | 0.51 | 0.110 |
| XGBoost | 0.178 (0.150 to 0.212) | 0.622 | 0.18 | 0.43 | 0.25 | 0.27 | 0.109 |

PR-AUC difference from the lines-changed baseline (positive is better):

- Baseline: rule score (3 of 6 factors): -0.039 to +0.021 (not distinguishable)
- Logistic regression: -0.022 to +0.013 (not distinguishable)
- Random forest: -0.031 to +0.007 (not distinguishable)
- Gradient boosting: -0.041 to +0.005 (not distinguishable)
- XGBoost: -0.034 to +0.013 (not distinguishable)

### Trained on requests, tested on flask

Training: 2227 commits. Test: 1667 commits, 114 bug-introducing (6.8%).

| Model | PR-AUC (95% interval) | ROC-AUC | Precision | Recall | F1 | FPR | Brier |
|---|---|---|---|---|---|---|---|
| Baseline: training prevalence | 0.068 (0.056 to 0.080) | 0.500 | 0.00 | 0.00 | 0.00 | 0.00 | 0.066 |
| Baseline: lines changed | 0.146 (0.111 to 0.201) | 0.703 | 0.15 | 0.42 | 0.22 | 0.17 | n/a |
| Baseline: rule score (3 of 6 factors) | 0.134 (0.090 to 0.197) | 0.573 | 0.29 | 0.12 | 0.17 | 0.02 | n/a |
| Logistic regression | 0.180 (0.124 to 0.253) | 0.679 | 0.29 | 0.17 | 0.21 | 0.03 | 0.061 |
| Random forest | 0.180 (0.129 to 0.252) | 0.703 | 0.20 | 0.32 | 0.25 | 0.09 | 0.063 |
| Gradient boosting | 0.165 (0.118 to 0.233) | 0.680 | 0.17 | 0.33 | 0.23 | 0.12 | 0.063 |
| XGBoost | 0.165 (0.120 to 0.236) | 0.682 | 0.17 | 0.39 | 0.24 | 0.14 | 0.063 |

PR-AUC difference from the lines-changed baseline (positive is better):

- Baseline: rule score (3 of 6 factors): -0.054 to +0.034 (not distinguishable)
- Logistic regression: -0.019 to +0.090 (not distinguishable)
- Random forest: -0.017 to +0.087 (not distinguishable)
- Gradient boosting: -0.032 to +0.074 (not distinguishable)
- XGBoost: -0.030 to +0.075 (not distinguishable)
