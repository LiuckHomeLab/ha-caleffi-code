# Caleffi CODE v0.1.2

- Fix login: la risposta reale del cloud annida il JWT in `jwt.token` (con `refresh_token` a livello superiore); il parser ora accetta questa forma e le varianti piatte, anche al refresh.
- Log diagnostico senza dati personali: solo status HTTP e chiavi del payload.
