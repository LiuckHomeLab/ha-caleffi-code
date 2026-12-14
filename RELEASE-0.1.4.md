# Caleffi CODE v0.1.4

- Sensore temperatura per zona (`sensor.caleffi_<zona>_temperatura`) per storico e grafici.
- `binary_sensor.caleffi_riscaldamento_attivo`: acceso quando almeno una zona è attiva (proxy caldaia), con elenco zone accese negli attributi. Lo storico di questa entità è la timeline generale di accensione.
- `sensor.caleffi_zone_accese`: conteggio zone attive.
- Lo storico accensioni per stanza è quello delle entità climate (heat/off) e dei sensori temperatura.
