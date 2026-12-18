## 0.1.15

- Avvisi aggregati batteria scarica e segnale debole: nuovi binary sensor
  `binary_sensor.caleffi_batterie_scariche` e
  `binary_sensor.caleffi_segnale_debole`, con conteggio, soglia, valore
  minimo ed elenco dispositivi negli attributi.
- Soglie configurabili nelle opzioni (predefinite: batteria 30%, RSSI 70
  sulla scala positiva Caleffi) e servizio notifica facoltativo
  (es. `notify.famiglia`): una sola notifica aggregata quando un
  dispositivo entra in allarme.
- Anti-spam: al riavvio gli allarmi già noti fanno da baseline e non
  vengono rinotificati; un dispositivo esce dall'allarme solo sopra
  soglia + 5 (isteresi), così valori oscillanti intorno alla soglia non
  generano notifiche ripetute.
- RSSI mancante in un poll parziale mantiene l'ultimo valore noto,
  come già avveniva per batteria e allarmi.
