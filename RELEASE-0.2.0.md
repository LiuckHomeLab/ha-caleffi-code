## 0.2.0

- **Deprecazioni climate risolte**: `current_temperature` /
  `target_temperature` sostituite dalle proprietà `native_*`
  (Home Assistant 2026.11+, avvisi nei log rimossi; versione minima
  aggiornata in `hacs.json`).
- **Trend batteria/RSSI persistente**: campioni salvati in Home
  Assistant (sopravvivono ai riavvii), pendenza al giorno e giorni
  stimati al raggiungimento della soglia negli attributi
  `trend_batteria`/`trend_rssi` dei sensori batteria; nuovo sensore
  `sensor.caleffi_batterie_da_sostituire` con i dispositivi in
  scadenza entro l'orizzonte configurabile (default 30 giorni).
  Nessuna previsione con campioni/giorni insufficienti (default
  minimi: 5 campioni, 7 giorni), andamento piatto o fit incerto;
  sostituzione batteria rilevata dal salto in alto e storico azzerato.
- **Copia impostazioni tra zone**: servizio
  `caleffi_code.copy_zone_settings` con validazione e dry-run di
  default (anteprima con risposta, nessuna modifica); copia modo e
  setpoint. La programmazione settimanale non è esposta dall'API
  nota e non viene copiata.
- **Assenza / pre-riscaldamento configurabile, spento di default**,
  senza entità preimpostate: presenza, meteo e orario di rientro si
  scelgono nelle opzioni. Preset assenza dopo ritardo configurabile
  con ripristino al rientro, anticipo pre-riscaldamento compensato
  dalla temperatura esterna, temperatura comfort o ripresa
  programmazione, tetto massimo e protezione antigelo. Zone
  spente/manuali mai forzate (antigelo escluso).
- **Finestra aperta per zona**:
  `binary_sensor.caleffi_<zona>_finestra_aperta` da calo rapido di
  temperatura (default 1,5 °C in 15 minuti, solo con zona in
  riscaldamento), conferma multi-campione anti-falsi-positivi,
  chiusura al recupero e evento `caleffi_code_window_opened`.
- Opzioni: svuotare un campo facoltativo (notifica, entità) lo
  rimuove davvero invece di farlo ricomparire al salvataggio.
