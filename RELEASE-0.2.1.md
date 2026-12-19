## 0.2.1

- **Fix flusso opzioni non caricabile (400 Bad Request)**: i campi
  entità facoltativi (presenza, meteo, orario di rientro) avevano
  default vuoto `""`, che l'EntitySelector di Home Assistant rifiuta
  come entity ID non valido, bloccando l'apertura delle opzioni.
  Ora il valore salvato viene precompilato come `suggested_value`
  solo se presente; senza valore il campo resta senza default e può
  essere lasciato vuoto o svuotato.
