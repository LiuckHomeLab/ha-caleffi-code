## 0.1.12

- Sensori batteria per singolo dispositivo: ogni testina valvola e ogni sensore di zona ha il suo sensore batteria in percentuale (device class battery), con tipo, seriale, RSSI, allarmi e firmware negli attributi. Nome «Batteria <zona> <dispositivo>».
- Se il cloud non riporta la batteria di un dispositivo, il sensore esiste comunque e legge sconosciuto; un poll parziale o un endpoint dispositivi in errore mantengono gli ultimi valori noti senza rompere i dati zona.
