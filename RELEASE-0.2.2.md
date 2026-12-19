## 0.2.2

- **Fix flusso opzioni ancora non caricabile (400 Bad Request)**: la
  causa residua non erano i campi entità corretti in 0.2.1, ma il
  campo soglia RSSI, unico campo numerico senza unità di misura:
  veniva passato `unit_of_measurement=None` al NumberSelector, che
  Home Assistant rifiuta (si aspetta una stringa), bloccando
  l'apertura dell'intero flusso opzioni. Ora la chiave viene omessa
  quando non c'è unità. Aggiunto test di regressione.
