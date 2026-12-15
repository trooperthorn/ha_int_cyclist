# <img src="brand/icon.png" width="80" height="80" align="right" /> Cyclist — Home Assistant Menstrual Cycle Tracker

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/integration)
[![Hass](https://img.shields.io/badge/Home%20Assistant-Integration-blue.svg?style=for-the-badge)](https://home-assistant.io)

A Home Assistant custom component that tracks menstrual cycles and surfaces fertility awareness data at a glance. Designed for privacy-conscious users who want to avoid or plan pregnancy using both calendar-based predictions and physiological symptoms.

> [!WARNING]
> **Medical Disclaimer:** This is a personal home automation tool, not a medical device. Always combine with other methods for contraception and consult with a professional.

---

## 🚀 Features

- **Privacy First:** All data is stored locally in your Home Assistant instance. No cloud, no subscriptions.
- **Calendar Predictions:** Automated 3-month forward-looking projections for periods and fertile windows.
- **Advanced Mode (Symptothermal Method):** Optional tracking for BBT, CM, and LH to confirm ovulation with precision.
- **Goal-Oriented:** Configure your goal as "Plan Pregnancy", "Avoid Pregnancy", or "Just Tracking" to receive tailored status updates.
- **Service Integration:** Easily log data from physical buttons, NFC tags, or custom dashboards.

---

## 📦 Installation

### HACS (Recommended)
1. Open **HACS** in Home Assistant.
2. Go to **Integrations** > **Custom Repositories**.
3. Add `https://github.com/your-username/cyclist` as an **Integration**.
4. Install **Cyclist** and restart Home Assistant.

### Manual
1. Copy the `custom_components/cyclist` folder to your `<config_dir>/custom_components/` directory.
2. Restart Home Assistant.

---

## ⚙️ Configuration

1. Go to **Settings > Devices & Services**.
2. Click **Add Integration** and search for **Cyclist**.
3. Configure your typical **Cycle Length** and **Period Duration**.
4. Set your primary **Goal**.

---

## 📈 Advanced Tracking

When you provide physiological data, Cyclist automatically upgrades from simple calendar estimates to data-driven confirmations.

- **Basal Body Temperature (BBT):** Confirm ovulation via the 3/6 rule (3 high temperatures above the previous 6).
- **Cervical Mucus (CM):** Identify your "Peak Day" based on high-quality fertile mucus.
- **LH Test Strips:** Record positive tests to identify the start of the fertile window.

### Available Sensors
- `sensor.cyclist_confirmed_ovulation`: Shows the cycle day ovulation was confirmed via symptoms.
- `sensor.cyclist_peak_day`: Shows the day of the detected CM or LH peak.
- `sensor.cyclist_fertility`: Dynamic status (Fertile, Low, Safer).
- `calendar.cyclist_predictions`: View your future cycle projections.

---

## 🛠️ Services

Every service takes an optional `config_entry_id` (shown as **Person** in the UI). It is required when more than one Cyclist entry is set up; without it the call is rejected rather than applied to everyone.

```yaml
action: cyclist.log_period_start
data:
  config_entry_id: <entry id>
  date: "2026-12-10"
```

### `cyclist.log_period_start`
Add a period start to the history. Accepts an optional `date:` for backdating; the newest start drives the cycle day.

### Period coming soon
`binary_sensor.<name>_period_coming_soon` is on during the days before the predicted start (3 by default; set `period_soon_days` in the options or `cyclist.update_settings`, 1 to 14). It uses the same cycle length as the other predictions, so with `learned` mode it follows your history. Good for automations, for example adding supplies to the shopping list when it turns on.

### `cyclist.remove_period_start`
Remove a logged start (`date:` required), for example one logged by mistake.

### Cycle length: fixed or learned
`cycle_length_mode` (in the integration options or `cyclist.update_settings`) is `fixed` by default: predictions use the cycle length you set. With `learned`, they use the average of the last four intervals between logged starts (10 to 80 days; starts within two days of each other count once), falling back to the fixed length until two starts are logged. `sensor.<name>_cycle_day` carries `period_starts`, and every sensor carries `learned_cycle_length`.

### `cyclist.log_bbt`, `cyclist.log_cm`, `cyclist.log_lh`
Log your daily observations directly from the UI or automations.

### `cyclist.log_symptom`
Quickly log common symptoms (cramps, headache, etc.) for easy automation access.

---

## 📊 Dashboard Example

### Cyclist card

The integration ships a gauge card and loads it on every dashboard, so no resource needs adding. It shows the month as a ring with the period, predicted periods, the fertile window and today. Tap the countdown to open a calendar, then tap a past day to log a period start there.

```yaml
type: custom:cyclist-card
entity: sensor.<name>_cycle_day
```

The card is adapted from the card in [nremey/HA_menstrual_gauge](https://github.com/nremey/HA_menstrual_gauge) (MIT).

### Example stack

Check the `lovelace_example.yaml` file for a complete vertical stack configuration to build your perfect cycle dashboard.

---

## 🤝 Support & Feedback

If you enjoy this integration, feel free to open an issue or pull request on GitHub!
