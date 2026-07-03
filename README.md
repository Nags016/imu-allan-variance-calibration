# 🎯 IMU Allan Variance Calibration Suite

[![Python Version](https://img.shields.io/badge/python-3.8+-blue.svg?logo=python&logoColor=white)](https://github.com/Nags016/imu-allan-variance-calibration)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A self-contained, high-performance Python toolkit to compute stochastic noise parameters of IMU sensors from ROS 2 bag files using **Overlapping Allan Variance** analysis. It automatically estimates the **noise density (white noise)** and **bias random walk** for both gyroscopes and accelerometers, outputting ready-to-use YAML configuration files for estimators like **OpenVINS**, **VINS-Mono**, **OKVIS**, and **Kalibr**.

---

## 🧠 Why Allan Variance?

Visual-Inertial Odometry (VIO) and SLAM algorithms model IMU sensor errors as stochastic processes. These estimators require four key parameters to characterize sensor noise:

*   **Gyroscope Noise Density** ($N_g$): White noise on angular velocity measurements.
*   **Gyroscope Random Walk** ($K_g$): Slowly varying bias drift on angular velocity.
*   **Accelerometer Noise Density** ($N_a$): White noise on linear acceleration measurements.
*   **Accelerometer Random Walk** ($K_a$): Slowly varying bias drift on linear acceleration.

Standard datasheets only provide nominal values under perfect laboratory conditions. In practice, actual sensor noise varies significantly depending on:
1.  **Individual silicon manufacturing differences.**
2.  **Vibrational dynamics of your physical mounting.**
3.  **Sensor temperature and power supply stability.**

**Allan Variance** is the standard method to identify these parameter values from a long, stationary dataset. 

---

## ⚡ Key Features

*   **Zero ROS Dependencies:** Extracts messages from ROS 2 bags directly to CSV using the lightweight Python `rosbags` library—no sourced ROS environment or building ROS packages required.
*   **Overlapping Allan Variance:** Uses the overlapping estimator method to significantly decrease the variance of the Allan deviation at long cluster times ($\tau$), yielding highly stable random-walk parameters.
*   **Automated Curve Fitting:** Performs least-squares fitting of log-log curves at target slopes of $-0.5$ (white noise region) and $+0.5$ (random walk region).
*   **Stationary Sanity Checks:** Analyzes the RMS of raw values to warn you if the IMU moved or experienced external vibrations during the recording.

---

## 📈 The Allan Deviation Curve

```
  Log Allan Deviation σ(τ)
    ^
    |  *
    |    *  White Noise (slope = -0.5)
    |      *
    |        *            *   Bias Random Walk (slope = +0.5)
    |          *        *
    |            *  * *
    +-----------------------------------> Log Cluster Time τ (sec)
                 ^
                 |
               Value at τ = 1s
```

*   **Noise Density ($N$):** Measured at cluster time $\tau = 1\text{ s}$ along the $-0.5$ slope line.
*   **Bias Random Walk ($K$):** Estimated along the $+0.5$ slope line at cluster time $\tau = 3\text{ s}$ (or calculated using $\sigma(\tau) = \frac{K}{\sqrt{3}}\sqrt{\tau}$).

---

## ⚙️ Prerequisites

Install the required Python packages:
```bash
pip3 install rosbags numpy pyyaml
```

---

## ⏱️ Calibration Pipeline in 4 Steps

### 1. Record a Stationary Dataset
Place your sensor package on a **completely stationary, vibration-free surface** (e.g., a solid concrete floor). Warm up the sensor for 20 minutes first. Record a ROS 2 bag of your IMU topic for at least **3 to 4 hours**:

```bash
ros2 bag record -o bags/imu_stationary_4h /camera/imu
```

---

### 2. Extract IMU Data to CSV
Extract raw measurements from the ROS 2 bag into a portable CSV file. This step runs on any computer and does not require ROS:

```bash
python3 scripts/extract_imu_csv.py bags/imu_stationary_4h --topic /camera/imu --output data/imu.csv
```

---

### 3. Run Allan Variance Analysis
Analyze the extracted CSV to fit the deviation curves and compute the parameters:

```bash
python3 scripts/analyze_allan.py data/imu.csv --name my_imu --output-dir results/
```

This command prints your estimated parameters directly to the console and generates:
1.  `results/my_imu_allan_curve.csv`: The complete raw Allan deviation curve data for plotting.
2.  `results/my_imu_kalibr_noise.yaml`: Your final stochastic noise parameters in Kalibr/OpenVINS format.

---

### 4. Apply to Kalibr Configuration
Inject the newly estimated noise parameters into your target Kalibr configuration file:

```bash
python3 scripts/apply_to_kalibr_imu_yaml.py results/my_imu_kalibr_noise.yaml --target path/to/kalibr_setup/config/imu.yaml
```
This script automatically performs a validation check, modifies only the four target parameters, and creates a timestamped backup of the target file.

---

## 📋 Comprehensive Automated Pipeline

Alternatively, run the extraction and analysis phases sequentially in a single step using the wrapper pipeline script:

```bash
./scripts/run_allan_pipeline.sh bags/imu_stationary_4h /camera/imu my_imu
```

---

## 📊 Understanding Your YAML Output

Your generated `my_imu_kalibr_noise.yaml` will look like this:

```yaml
# Stochastic noise values from Allan deviation analysis.
# Source CSV: data/imu.csv
# Duration: 14400.00 s, estimated_rate: 200.000 Hz
accelerometer_noise_density: 0.002477306591
accelerometer_random_walk: 0.000119475442
gyroscope_noise_density: 0.000412614211
gyroscope_random_walk: 0.000008440079
```

---

## 📄 License
This project is licensed under the **MIT License**. See the `LICENSE` file for details.
