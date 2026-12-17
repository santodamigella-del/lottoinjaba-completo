# LottoInJava

LottoInJava è un'applicazione Java per consultare, aggiornare e analizzare gli archivi delle estrazioni del Lotto e del SuperEnalotto.
La versione principale distribuita nel repository è un'applicazione desktop JavaFX per Linux, disponibile anche come AppImage.

> I risultati sono statistiche descrittive su dati storici. Non costituiscono una garanzia di vincita, non modificano le probabilità matematiche del gioco e non devono essere interpretati come consigli finanziari.

## Cosa offre

- Archivio delle estrazioni Lotto con filtro per data, numero, concorso e ruota.
- Aggiornamento online da più fonti, con verifica incrociata delle estrazioni.
- Importazione CSV nel formato Lotto.
- Archivio SuperEnalotto separato dal Lotto, con importazione, aggiornamento online e backup.
- Tecniche statistiche basate su frequenze, ritardi, spie, cicli, posizioni, convergenze, isotopia, Fibonacci e altri motori condivisi.
- Backtest walk-forward e verifica su periodi distinti.
- Evidenziazione nell'archivio: spia verde e numeri selezionati/risultati rossi.
- Quadro estrazionale, tabellone 1-90, classifiche di numeri caldi/freddi e prontuario vincite.
- Temi grafici, ricerca, impostazioni persistenti e gestione delle giocate.
- Integrazione facoltativa con Google Gemini tramite chiave API.
- Guida HTML/PDF completa inclusa nel repository.
- Codice sorgente condiviso tra le parti desktop e Android.

## Struttura del progetto

```text
lottoinjaba-completo/
├── app/
│   └── src/main/java/
│       ├── analysis/       Motori statistici condivisi
│       ├── data/           Importazione, cache e salvataggio dati
│       ├── model/          Estrazioni, giocate e parser
│       └── ui/             Componenti dell'interfaccia Android
├── desktop/
│   ├── src/main/java/      Interfaccia JavaFX e integrazioni desktop
│   ├── src/main/resources/ Icone, temi CSS e guide HTML
│   ├── docs/               Guide HTML/PDF
│   ├── packaging/          Icona e descrittore desktop Linux
│   ├── pom.xml             Build Maven
│   └── build-appimage.sh   Creazione dell'AppImage
├── LICENSE
└── README.md
```

La cartella `app/src/main/java/com/example/lottoinjava/analysis` e la cartella `model` contengono la logica riutilizzata dalla versione desktop grazie alla configurazione Maven. Il progetto desktop quindi non duplica i principali calcoli in una seconda implementazione.

## Tecnologie

- Java 17 per la compilazione desktop.
- JavaFX 21.0.5 per l'interfaccia grafica.
- Maven per compilazione e creazione del JAR.
- org.json per JSON.
- jsoup per l'elaborazione HTML.
- Java HTTP Client per aggiornamenti online e Gemini.
- AppImage per la distribuzione Linux autonoma.

## Avvio rapido

È disponibile un eseguibile già compilato:

```bash
chmod +x LottoInJava-1.0-x86_64.AppImage
./LottoInJava-1.0-x86_64.AppImage
```

Se l'ambiente non dispone di FUSE:

```bash
./LottoInJava-1.0-x86_64.AppImage --appimage-extract-and-run
```

Al primo avvio l'archivio è vuoto. Puoi:

1. premere **Importa CSV** e selezionare uno storico compatibile;
2. premere **Aggiorna online** per scaricare e consolidare più fonti;
3. usare **Ricostruisci archivio Lotto** per integrare nuovamente le fonti disponibili.

## Compilazione desktop

### Dipendenze

#### Ubuntu/Debian

```bash
sudo apt update
sudo apt install openjdk-21-jdk maven
```

#### Arch Linux/EndeavourOS

```bash
sudo pacman -S jdk21-openjdk maven curl fuse2 gtk3
```

### Eseguire senza AppImage

```bash
cd desktop
mvn clean package
java -jar target/lottoinjava-desktop-1.0-all.jar
```

### Creare l'AppImage su Linux

```bash
cd desktop
chmod +x build-appimage.sh
./build-appimage.sh
```

Lo script esegue Maven, crea un'immagine applicativa con `jpackage` e usa appimagetool per produrre:

```text
desktop/LottoInJava-1.0-x86_64.AppImage
```

## Importazione CSV Lotto

L'importatore accetta due forme principali:

**Una estrazione per riga, con tutte le 11 ruote:**

```csv
Concorso,Data,Bari1,Bari2,Bari3,Bari4,Bari5,Milano1,...
2025001,08/03/2025,12,34,56,78,90,...
```

**Una ruota per riga:**

```csv
Concorso;Data;Ruota;N1;N2;N3;N4;N5
2025001;08/03/2025;Bari;12;34;56;78;90
```

Sono accettati separatori a virgola, punto e virgola o tabulazione. Le righe di intestazione sono ignorate.
Le estrazioni valide contengono cinque numeri distinti compresi tra 1 e 90 per ciascuna ruota.

## Archivi e configurazione

I dati desktop sono memorizzati nella cartella locale:

```text
$XDG_DATA_HOME/lottoinjava/
```

oppure, se `XDG_DATA_HOME` non è impostato:

```text
~/.local/share/lottoinjava/
```

File principali:

| File | Contenuto |
|---|---|
| `lotto_archive.json` | Archivio Lotto |
| `giocate.json` | Giocate salvate |
| `superenalotto_archive.csv` | Archivio SuperEnalotto |
| `settings.properties` | Tema, aggiornamento automatico e impostazioni blu |
| `tecniche_salvate.properties` | Parametri tecniche salvati |
| `gemini_key.txt` | Chiave Google Gemini, salvata con permessi riservati dove supportato |
| `fonti_extra.txt` | Fonti online Lotto aggiuntive |
| `backups/` | Copie di sicurezza degli archivi |
| `diagnostica/` | Pagine HTML salvate quando una fonte online non viene riconosciuta |

Prima di sostituire un archivio viene conservata una copia di sicurezza nella cartella `backups/`.

## Aggiornamento Lotto online

**Aggiorna online** interroga in parallelo le fonti configurate e consolida i dati usando la data dell'estrazione come chiave primaria.
Per ogni data viene preferita la versione confermata da più fonti; a parità di conferme prevale la fonte con priorità maggiore.
Il rapporto finale indica fonti raggiungibili, ultima data disponibile, ritardi, conferme e discrepanze.

Fonti integrate:

- Archivio ufficiale Brightstar ZIP.
- LottoCED.
- Xamig.
- Lottologia.
- Lottologia TXT.
- Numeri-Lotto.
- QuiFinanza.
- Fonti extra definite dall'utente.

Per aggiungere una fonte:

```text
# Nome|URL
MioSito|https://example.com/lotto/archivio-{anno}/
```

Creare il file `~/.local/share/lottoinjava/fonti_extra.txt`, oppure usare `$XDG_DATA_HOME/lottoinjava/fonti_extra.txt`.
Il segnaposto `{anno}` viene sostituito con gli anni richiesti.

## SuperEnalotto

Il modulo **🎱 SuperEnalotto** è separato dall'archivio Lotto.

Include:

- Importazione CSV sostitutiva con deduplicazione per data.
- Backup automatico prima della sostituzione o del reset.
- Aggiornamento da fonti CSV configurate.
- Analisi post-spia con frequenza, cicli e posizione.
- Motore statistico, ciclometria, coppie/terni/quartine/sestine.
- Resoconto unificato dei motori.
- Backtest walk-forward e confronto appaiato tra modelli.
- Backtest ciclometrico, holdout e verifica sadica.
- Evidenziazione dei colpi disponibili nei cicli aperti.
- Archivio visualizzato come schede con palline principali.

Il CSV atteso supporta intestazioni `DATA`/`DATE`, `N1`–`N6` e colonne facoltative `CONCORSO`, `JOLLY`, `SUPERSTAR`.

## Google Gemini

Gemini è facoltativo. Puoi configurarlo:

1. dalla finestra **Chiave API** inserendo il valore manualmente;
2. tramite la variabile d'ambiente `GEMINI_API_KEY`;
3. creando `gemini_key.txt` nella cartella dati.

Il client elenca i modelli disponibili, prova modelli Flash principali e alcune riserve, quindi propone un riepilogo locale se Gemini non risponde.
La chiave non viene mostrata nei rapporti.

```bash
GEMINI_API_KEY="la-tua-chiave" java -jar desktop/target/lottoinjava-desktop-1.0-all.jar
```

## Parte Android

Il repository include sorgenti Android riutilizzabili in `app/src/main/java`, ma non include un progetto Gradle completo, risorse Android e manifest compilabili all'apice del repository.
Questi sorgenti possono essere integrati in un progetto Android Studio o una build Android già predisposta. La logica di analisi e i modelli sono condivisi con il programma desktop.

## Guide incluse

- `desktop/docs/guida_completa_lottoinjava.html`
- `desktop/docs/guida_completa_lottoinjava.pdf`
- `desktop/docs/guida_tecniche_superenalotto.html`
- `desktop/docs/guida_tecniche_superenalotto.pdf`

Le stesse guide sono disponibili come risorse Java nell'applicazione desktop.

## Licenza

Il progetto è distribuito con licenza GNU General Public License v3.0.
Consulta il file [LICENSE](LICENSE).
