## 0.1.13

- Codici allarme decodificati in italiano dalle stringhe dell'app ufficiale: gli attributi dei sensori batteria mostrano `allarmi` come descrizioni (es. 0x8000 = comunicazione con il gateway assente) e `allarmi_codice` in esadecimale; il binary sensor allarme zona espone `allarmi_descrizione` con dispositivo e descrizione. Bit non documentati restano come hex, nessuna descrizione inventata.
- Tipi dispositivo dai codici reali: 1 = valvola, 2 = sensore pro, 3 = sensore (prima `tipo` era vuoto).
