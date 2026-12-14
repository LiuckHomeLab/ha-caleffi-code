# Caleffi CODE v0.1.0

Prima versione dell'integrazione Home Assistant per Caleffi CODE®.

## Novità

- Config flow con email/password dell'app Caleffi CODE, validazione reale
  del login e messaggi d'errore distinti (credenziali, rete, TLS)
- Lettura di tutti i gateway dell'account e delle loro zone dal cloud
  Caleffi (`connect.caleffi.com/api/v4`), polling configurabile
  (default 5 minuti), refresh automatico del token su 401
- Entità `climate` per zona: temperatura attuale e setpoint, heat/off,
  preset Auto/Eco/Vacanza/Manuale/Boost/Pulizia, impostazione setpoint
  e preset
- Binary sensor di allarme per zona
- Traduzioni italiano/inglese, icone brand

## Da verificare alla prima prova reale

- Eventuale certificato client (mTLS) richiesto dal server
- Scala temperature (assunti decimi di grado)
- Comportamento login concorrente con l'app

API non documentata pubblicamente: integrazione non affiliata a Caleffi.
