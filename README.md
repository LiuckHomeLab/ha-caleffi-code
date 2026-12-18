# Caleffi CODE per Home Assistant

Integrazione custom che collega il sistema di termoregolazione **Caleffi CODE®**
(gateway normali e PRO, teste Comfort Control, sensori) a Home Assistant
tramite il cloud Caleffi usato dall'app ufficiale. Ogni zona diventa
un'entità `climate` con temperatura attuale, setpoint e funzioni rapide
come preset.

![Esempio card climate](docs/images/card-climate.png)

## Funzioni

- Tutti i gateway dell'account in un'unica configurazione
- Entità `climate` per zona: temperatura attuale/setpoint, heat/off,
  preset Auto, Eco, Vacanza, Manuale, Boost (Party), Pulizia
- Impostazione setpoint (passa in Manuale, come dall'app) e preset
- Binary sensor "Allarme zona" quando la zona riporta allarmi/warning
- Sensore batteria per ogni dispositivo di zona (testina valvola,
  sensore, sensore pro): percentuale, tipo, seriale, RSSI e allarmi
  negli attributi; batteria non riportata dal cloud = sconosciuta
- Polling configurabile (default 5 minuti), refresh token automatico
- Avvisi aggregati batteria scarica / segnale debole: binary sensor
  `binary_sensor.caleffi_batterie_scariche` e
  `binary_sensor.caleffi_segnale_debole` con elenco dispositivi;
  soglie configurabili (default batteria 30%, RSSI 70) e notifica
  facoltativa solo quando un dispositivo entra in allarme

## Installazione

### Marketplace / HACS
Aggiungi questo repository come repository personalizzato
(`https://github.com/LiuckHomeLab/ha-caleffi-code`, categoria Integrazione),
scarica **Caleffi CODE** e riavvia Home Assistant.

### Manuale
Copia `custom_components/caleffi_code/` nella cartella
`custom_components/` della tua configurazione e riavvia.

> Scaricare l'integrazione non la installa: va poi aggiunta da
> **Impostazioni → Dispositivi e servizi → Aggiungi integrazione →
> Caleffi CODE**, inserendo email e password dell'app Caleffi CODE.

## Configurazione

Email e password sono quelle dell'**app** Caleffi CODE (la dashboard web
`cloud.caleffi.com/caleffi-code` è un sistema diverso e non le accetta).
Nelle opzioni puoi cambiare l'intervallo di aggiornamento, le soglie di
avviso batteria/RSSI e il servizio notifica facoltativo
(es. `notify.famiglia`; vuoto = solo binary sensor, nessuna notifica).
Al riavvio gli allarmi già presenti non vengono rinotificati.

## Limiti noti

- **Cloud**: dipende dai server Caleffi e da un'API non documentata
  pubblicamente; può cambiare senza preavviso.
- **mTLS da verificare**: l'app contiene codice per un certificato client;
  se il server lo richiedesse, il login fallirebbe con errore TLS e
  l'integrazione andrebbe estesa.
- **Scala temperature**: i valori sono interpretati in decimi di grado
  (205 = 20,5 °C) quando > 40, come nei registri ModBus Caleffi.
- La programmazione settimanale si gestisce ancora dall'app Caleffi.
- Login concorrenti app + Home Assistant da verificare sul campo.

## Licenza

MIT — vedi [LICENSE](LICENSE). Progetto non affiliato a Caleffi S.p.A.
