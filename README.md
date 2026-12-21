# Caleffi CODE per Home Assistant

![Caleffi CODE](custom_components/caleffi_code/brand/logo.png)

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
- Trend batteria/RSSI persistente (campioni salvati in Home Assistant,
  sopravvivono ai riavvii): pendenza al giorno e giorni stimati alla
  soglia negli attributi `trend_batteria`/`trend_rssi` dei sensori
  batteria, più il sensore `sensor.caleffi_batterie_da_sostituire`
  con i dispositivi da sostituire entro l'orizzonte configurabile.
  Nessuna previsione con dati insufficienti (campioni/giorni minimi
  configurabili) o con andamento piatto/incerto; un salto in alto
  della batteria (sostituzione) azzera lo storico precedente
- Rilevamento finestra aperta per zona
  (`binary_sensor.caleffi_<zona>_finestra_aperta`): calo rapido di
  temperatura con soglia e finestra temporale configurabili, solo
  con zona in riscaldamento (configurabile), conferma su più campioni
  contro i falsi positivi, chiusura al recupero; evento
  `caleffi_code_window_opened` sul bus all'apertura
- Servizio `caleffi_code.copy_zone_settings`: copia modo (preset) e
  setpoint da una zona ad altre, con validazione e **dry-run di
  default** che restituisce l'anteprima senza cambiare nulla.
  La programmazione settimanale non è esposta dall'API nota e non
  viene copiata (l'anteprima lo segnala se presente nei dati grezzi)
- Automazione assenza / pre-riscaldamento **spenta di default** e
  senza entità preimpostate: scegli tu entità presenza, meteo e
  orario di rientro nelle opzioni. In assenza (dopo il ritardo
  configurabile) le zone in Auto/Manuale passano al preset assenza
  e vengono ripristinate al rientro; prima del rientro previsto le
  zone in Eco/Vacanza ripartono con anticipo compensato dalla
  temperatura esterna; protezione antigelo sotto la soglia
  configurabile. Zone spente/manuali non vengono mai forzate
  (antigelo escluso) e la temperatura impostata è limitata dal
  massimo configurabile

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
Sempre nelle opzioni: orizzonte e requisiti minimi delle previsioni
batteria, soglie del rilevamento finestra aperta e l'automazione
assenza/pre-riscaldamento (da attivare esplicitamente, scegliendo
entità presenza/meteo/rientro; svuotare un campo lo rimuove davvero).

## Limiti noti

- **Cloud**: dipende dai server Caleffi e da un'API non documentata
  pubblicamente; può cambiare senza preavviso.
- **mTLS da verificare**: l'app contiene codice per un certificato client;
  se il server lo richiedesse, il login fallirebbe con errore TLS e
  l'integrazione andrebbe estesa.
- **Scala temperature**: i valori sono interpretati in decimi di grado
  (205 = 20,5 °C) quando > 40, come nei registri ModBus Caleffi.
- La programmazione settimanale si gestisce ancora dall'app Caleffi:
  l'API nota non la espone, quindi nemmeno la copia tra zone la include.
- Le previsioni batteria/RSSI sono estrapolazioni lineari dai campioni
  raccolti: servono giorni di storico prima che compaiano e restano
  stime, non garanzie.
- Il rilevamento finestra aperta è euristico (calo di temperatura):
  con polling lento o sensore lontano dalla finestra può non scattare.
- Richiede Home Assistant 2026.11 o successivo (proprietà climate
  `native_*`).
- Login concorrenti app + Home Assistant da verificare sul campo.

## Licenza

MIT — vedi [LICENSE](LICENSE). Progetto non affiliato a Caleffi S.p.A.
