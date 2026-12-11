# Changelog

## 1.1.0 — 2026-12-10

Dashboard correction (reviewer comment on the accompanying paper).

* A wearable that is online but has no valid measured pulse reading (sensor not on the finger,
  acquiring, motion pause, no PPG sensor, or a simulated value flagged `W_HR_SYNTH`) is no longer
  shown as `NORMAL`. Its card shows `NO READING`, and the situation assessment lists it as
  "no valid pulse reading — status not confirmed".
* The banner never shows "All clear". Without alarms it reads "No alarm · personnel status not
  confirmed" when any wearable lacks a valid reading, "No alarm from fixed nodes" when no wearable
  reports, and otherwise "No alarm raised" with the count of wearables that have a valid reading.
* The default assessment text states that the absence of an alarm does not confirm safety.
* The same page is embedded in `firmware/gateway/src/main.cpp` and served by
  `interface/mock_gateway.py`; the two copies are identical. Packet formats, firmware logic on the
  nodes, the HTTP API and the simulator are unchanged.
* New screen captures of the v1.1.0 dashboard served by the simulator in all four scenarios
  (`docs/figures/simulator_*_v1.1.0.png`, synthetic data).


## 1.0.0 — 2026-10-21

First archived release of the bench prototype.

* Gateway AG1: ESP-NOW receiver for fixed and wearable nodes, Wi-Fi access point
  `UMSF_AG1`, local dashboard (`/`), JSON API (`/api`), alarm reset (`/reset`), latched
  alarms, link-loss detection (5 s), serial EVENT/W CSV log.
* Wearable W01–W03: on-node heart-rate estimation (MAX30102), motion gating and
  impact detection (MPU-6050), skin temperature (DS18B20), SOS button, explicit
  `W_HR_SYNTH` flag for simulated heart rate.
* English-language dashboard (personnel, structural monitoring, signs of life,
  situation assessment, event log).
* Documentation of hardware, packet formats and the HTTP API. Offline interface
  simulator with synthetic data.
