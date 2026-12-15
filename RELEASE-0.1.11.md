## 0.1.11

- Riscaldamento attivo: niente più pulsii Caldo/Normale di pochi secondi. I poll parziali del cloud (zone mancanti, quick function o allarmi assenti) mantengono gli ultimi valori noti invece di azzerare lo stato, e un cambio on/off viene confermato solo se dura almeno 60 secondi.
- Allarmi zona: un poll parziale non cancella più un allarme attivo.
- L'entità riscaldamento attivo ha ora il nome «Riscaldamento attivo» invece dell'entity_id.
