# Caleffi CODE v0.1.3

- Fix v0.1.2: la funzione di estrazione token non era stata inserita nel file (NameError, "errore imprevisto" in configurazione). Ora presente e testata con il payload reale `jwt.token`.
- Il config flow registra l'eccezione completa nel log in caso di errore imprevisto.
