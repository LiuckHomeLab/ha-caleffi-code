<p align="center">
  <img src="custom_components/caleffi_code/brand/logo.png" alt="Caleffi CODE" width="520">
</p>

# Caleffi CODE per Home Assistant

Collega il sistema di termoregolazione **Caleffi CODE®** (gateway
normali e PRO, teste Comfort Control, sensori) a Home Assistant tramite
il cloud Caleffi usato dall'app ufficiale. Ogni zona diventa un'entità
`climate` nativa: temperatura attuale, setpoint e funzioni rapide come
preset, da usare con le card climate/thermostat di Home Assistant.

Questa integrazione non ha una card propria: le zone sono entità
`climate` standard, quindi si mostrano con le card native.

```yaml
# Esempio plancia: card thermostat nativa su una zona
type: thermostat
entity: climate.soggiorno  # la tua zona
```

## Entità

| Entità | Cosa mostra / fa |
|---|---|
| `climate` per zona | Temperatura attuale e setpoint, heat/off, preset Auto, Eco, Vacanza, Manuale, Boost (Party), Pulizia. Impostare il setpoint passa in Manuale, come dall'app |
| `select` per gateway | Preset rapido dell'intero gateway |
| `sensor` temperatura per zona | Temperatura misurata, per grafici e automazioni |
| `binary_sensor` «Allarme zona» | Quando la zona riporta allarmi/warning |
| `binary_sensor` «Finestra aperta» per zona | Calo rapido di temperatura con soglia e finestra temporale configurabili, conferma su più campioni; evento `caleffi_code_window_opened` sul bus |
| `sensor` batteria per dispositivo | Percentuale di testina valvola, sensore e sensore pro, con tipo, seriale, RSSI e allarmi negli attributi; batteria non riportata dal cloud = sconosciuta |
| `binary_sensor` batterie scariche / segnale debole | Avvisi aggregati con elenco dispositivi; soglie configurabili (default batteria 30%, RSSI 70) e notifica facoltativa solo quando un dispositivo entra in allarme |
| `sensor` «Batterie da sostituire» | Previsione dalla scarica osservata (trend persistente, sopravvive ai riavvii): dispositivi da sostituire entro l'orizzonte configurabile. Nessuna previsione con dati insufficienti |
| Sensori di riepilogo | Zone attive, riscaldamento attivo, ore caldaia di oggi |

Tutti i gateway dell'account stanno in un'unica configurazione.

## Funzioni

- Polling configurabile (default 5 minuti), refresh token automatico.
- Servizio `caleffi_code.copy_zone_settings`: copia modo (preset) e
  setpoint da una zona ad altre, con validazione e **dry-run di
  default** che restituisce l'anteprima senza cambiare nulla.
- Automazione assenza / pre-riscaldamento **spenta di default** e senza
  entità preimpostate: scegli tu entità presenza, meteo e orario di
  rientro nelle opzioni. In assenza le zone in Auto/Manuale passano al
  preset assenza e vengono ripristinate al rientro; prima del rientro
  le zone in Eco/Vacanza ripartono con anticipo compensato dalla
  temperatura esterna; protezione antigelo sotto la soglia
  configurabile. Zone spente/manuali non vengono mai forzate
  (antigelo escluso).

## Installazione

### Marketplace / HACS

Aggiungi questo repository come repository personalizzato
(`https://github.com/LiuckHomeLab/ha-caleffi-code`, categoria
Integrazione), scarica **Caleffi CODE** e riavvia Home Assistant.

### Manuale

Copia `custom_components/caleffi_code/` nella cartella
`custom_components/` della tua configurazione e riavvia.

> Scaricare l'integrazione non la installa: va poi aggiunta da
> **Impostazioni → Dispositivi e servizi → Aggiungi integrazione →
> Caleffi CODE**, inserendo email e password dell'app Caleffi CODE.

Richiede Home Assistant 2026.11 o successivo.

## Configurazione

Email e password sono quelle dell'**app** Caleffi CODE (la dashboard
web `cloud.caleffi.com/caleffi-code` è un sistema diverso e non le
accetta). Nelle opzioni: intervallo di aggiornamento, soglie di avviso
batteria/RSSI e servizio notifica facoltativo (es. `notify.famiglia`;
vuoto = solo binary sensor, nessuna notifica), orizzonte e requisiti
minimi delle previsioni batteria, soglie del rilevamento finestra
aperta e automazione assenza/pre-riscaldamento (da attivare
esplicitamente). Al riavvio gli allarmi già presenti non vengono
rinotificati.

## Limiti noti

- **Programmazione settimanale solo nell'app Caleffi**: l'API nota non
  la espone, quindi da Home Assistant cambi modo e temperatura
  obiettivo, e nemmeno la copia tra zone la include.
- **Cloud**: dipende dai server Caleffi e da un'API non documentata
  pubblicamente; può cambiare senza preavviso. Login concorrenti
  app + Home Assistant da verificare sul campo.
- **mTLS da verificare**: l'app contiene codice per un certificato
  client; se il server lo richiedesse, il login fallirebbe con errore
  TLS e l'integrazione andrebbe estesa.
- Le previsioni batteria/RSSI sono estrapolazioni lineari dai campioni
  raccolti: servono giorni di storico prima che compaiano e restano
  stime, non garanzie.
- Il rilevamento finestra aperta è euristico (calo di temperatura):
  con polling lento o sensore lontano dalla finestra può non scattare.

## Licenza

MIT — vedi [LICENSE](LICENSE). Progetto non affiliato a Caleffi S.p.A.
