# Caleffi CODE 0.2.4

- **Riscaldamento attivo solo con richiesta reale**: una zona in Auto con temperatura ambiente sopra il target non conta più come accesa. Prima il sensore aggregato, il conteggio zone e le ore caldaia consideravano attiva ogni zona non spenta, anche con valvola chiusa e termosifone freddo.
- La richiesta calore usa la stessa isteresi di `hvac_action`: zona abilitata, non estate, ambiente sotto target − 0,2 °C. L'API cloud non espone la posizione della valvola, quindi resta una stima dichiarata, non una misura diretta.
- Aggiunto attributo `richiesta_calore` alle entità climate di zona.
- Entity_id, configurazioni e comandi invariati.
