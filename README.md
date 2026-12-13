<p align="center">
  <img src="assets/logo.png" alt="Heat Pump Cycle Counter Logo" width="160" />
</p>

# Heat Pump Cycle Counter for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

Eine komplett über die Home-Assistant-UI konfigurierbare **Custom Integration** zum Erkennen, Klassifizieren (Heizen vs. Warmwasser) und Zählen von Wärmepumpen-Starts aus einem Vorlauftemperatur-Sensor – optional kombiniert mit einem Leistungssensor (**Sensor-Fusion**).

## Features

- **100 % UI-konfigurierbar** über *Config Flow* & *Options Flow* (keine YAML-Konfiguration nötig, mehrere Instanzen möglich)
- **3 Temperatur-Erkennungsmodi**:
  - **Feste Hysterese** (`hysteresis`): Start ≥ X °C, Stopp ≤ Y °C (z. B. 29,0 °C / 27,5 °C)
  - **Dynamisches Delta** (`delta`): Start bei Temperaturanstieg ≥ +ΔT, Stopp bei Abfall ≥ −ΔT *(ganzjährig nutzbar, auch in der Übergangszeit bei niedriger Heizkurve)*
  - **Sollwert-relativ** (`setpoint`): Relativ zu einem optionalen Vorlauf-Sollwert-Sensor
- **Optionale Leistungssensor-Einbindung (Sensor-Fusion)**:
  - **Gesamt-Hausverbrauch** (`house_total`): Vorlauftemperatur verhindert Fehlalarme durch andere Verbraucher (Herd, Waschmaschine etc.), während der Leistungssprung über der gleitenden Grundlast den **exakten Start-/Stopp-Zeitpunkt und die reale Taktlaufzeit** bestimmt (ideal bei Cloud-Sensoren mit 30-Minuten-Polling wie myVAILLANT).
  - **Dedizierter WP-Leistungszähler** (`dedicated`): Leistung steuert Start/Stopp sekundengenau, Vorlauftemperatur klassifiziert zusätzlich Heizen vs. Warmwasser.
- **Heizen vs. Warmwasser (DHW)**: Takte oberhalb einer konfigurierbaren Temperaturschwelle (Standard: 40 °C) werden automatisch als Warmwasser-Starts klassifiziert.
- **Neustart-sicher**: Alle Zähler nutzen `RestoreSensor` und `state_class: total_increasing` (direkt kompatibel mit Home-Assistant-Langzeitstatistiken & Verbrauchszählern / Utility Meter).
- **Services**: `heatpump_cycle_counter.reset_counters` und `heatpump_cycle_counter.set_counters` zum Zurücksetzen oder Angleichen an den Zählerstand am Gerät.

## Erzeugte Entitäten

Pro konfigurierter Wärmepumpe wird ein Gerät mit folgenden Entitäten angelegt:

| Entität | Typ | Beschreibung |
| :--- | :--- | :--- |
| `binary_sensor.<name>_running` | Binary Sensor | Aktiv / Standby (inkl. Attribute für Modus, Peak-Temperatur, Startzeit) |
| `sensor.<name>_mode` | Enum Sensor | `idle` / `heating` / `dhw` |
| `sensor.<name>_starts_total` | Counter (`total_increasing`) | Gesamte Kompressor-Starts |
| `sensor.<name>_heating_starts_total` | Counter (`total_increasing`) | Heiz-Starts gesamt |
| `sensor.<name>_dhw_starts_total` | Counter (`total_increasing`) | Warmwasser-Starts gesamt |
| `sensor.<name>_starts_today` | Counter (`total_increasing`) | Starts heute (Reset um 00:00 Uhr) |
| `sensor.<name>_heating_starts_today` | Counter (`total_increasing`) | Heiz-Starts heute |
| `sensor.<name>_dhw_starts_today` | Counter (`total_increasing`) | Warmwasser-Starts heute |
| `sensor.<name>_last_cycle_duration` | Duration (`min`) | Dauer des letzten abgeschlossenen Takts |
| `sensor.<name>_avg_cycle_duration_24h` | Duration (`min`) | Durchschnittliche Taktlaufzeit der letzten 24 Stunden |
| `sensor.<name>_avg_cycle_duration_7d` | Duration (`min`) | Durchschnittliche Taktlaufzeit der letzten 7 Tage |
| `sensor.<name>_last_start_time` | Timestamp | Zeitpunkt des letzten Starts |

## Installation

### Über HACS (empfohlen)
1. In Home Assistant **HACS → Integrationen** öffnen.
2. Oben rechts auf das Drei-Punkte-Menü → **Benutzerdefinierte Repositories**.
3. Repository-URL `https://github.com/it00x32/ha-heatpump-cycle-counter` mit Kategorie **Integration** hinzufügen.
4. **Heat Pump Cycle Counter** herunterladen und Home Assistant neu starten.
5. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach *Heat Pump Cycle Counter* suchen und einrichten.

### Manuelle Installation
Den Ordner `custom_components/heatpump_cycle_counter` in dein Home-Assistant-Verzeichnis `/config/custom_components/` kopieren und Home Assistant neu starten.

## Beispiel-Konfiguration (Vaillant myVAILLANT)
- **Vorlauftemperatur-Sensor**: `sensor.h13_circuit_0_current_flow_temperature`
- **Erkennungsmodus**: `hysteresis` (Start: `29.0 °C`, Stopp: `27.5 °C`) oder `delta` (`+2.0 °C` / `-2.0 °C`)
- **Leistungssensor (optional)**: `sensor.hausverbrauch` im Modus `house_total` (`800 W` / `300 W`)
- **Warmwasser-Schwelle**: `40.0 °C`

## Tests ausführen

```bash
python3 -m unittest discover -s tests -v
```
