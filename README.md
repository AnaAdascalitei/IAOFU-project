# Second Reader

**Adnotare biomedicală asistată de AI, cu decizia finală la om.**
Proiect IAOFU (Inteligență artificială orientată către factorul uman), Master Știința Datelor, 2026–2027.

AI-ul „scrie cu creionul”: marchează bolile, substanțele, genele și alte entități din
texte științifice și arată cât de sigur este. Omul „confirmă cu pixul”: acceptă,
respinge, corectează sau adaugă fiecare marcaj. Sistemul învață din corecturi.

![Interfața de adnotare](docs/interfata_adnotare.png)

## Legătura cu tema 6 din lista cursului

| Tema 6 | Second Reader |
|---|---|
| IA sugerează teme, metafore, emoții | IA sugerează entități biomedicale, cu nivel de încredere |
| Utilizatorii acceptă / resping / editează sugestiile | ✓ Accept, ✗ Resping, ✏️ Corectez, Adaugă, ↶ Anulează |
| Sistemul învață din corecțiile utilizatorului | Termenii confirmați sunt propuși automat mai departe, cei respinși nu mai sunt propuși; tipuri noi de entități definite de utilizator |
| Hărți semantice vizualizează conținutul textului | Tab-ul „Hartă semantică”: entitățile legate prin apariția în aceeași propoziție |
| Măsoară încărcătura cognitivă, încrederea și utilitatea | Tab-ul „Chestionar” (NASA-TLX, încredere, utilitate) + timpul și acțiunile înregistrate |
| Eseu: Schimbă AI modul în care citim? | Eseul final |

## Instalare

```bash
pip install -r requirements.txt
```

Python 3.10+. Corpusurile BC5CDR și NCBI Disease se descarcă automat la prima rulare în `data/`.
Pentru BioRED, vezi secțiunea [Date](#date).

## Pornire

```bash
streamlit run app.py
```

Pe Windows, dacă `streamlit` nu e recunoscut în terminal:

```bash
python -m streamlit run app.py
```

La prima pornire modelul se antrenează (≈ 1 minut). Aplicația se oprește cu `Ctrl + C` în terminal.

## Interfața

**Bara laterală**

- **Mod**
  - **Fișier**: încarci un articol (PDF cu text selectabil, Word, TXT) din calculator sau
    din folderul `articole/`.
  - **Studiu**: 8 abstracte din setul de test BC5CDR, pentru studiul cu utilizatori.
  - **Text liber**: lipești un fragment științific.
- **Model AI**: BC5CDR, BioRED, Combinat sau Silver (vezi [Modele](#modele)).

**Ecranul de adnotare**

- **Stânga:** documentul. La PDF apare pagina originală, cu propunerile desenate pe ea:
  contur = nedecis, fundal = confirmat, chenar galben = propunerea curentă.
- **Dreapta:** lista propunerilor, fiecare cu fragmentul din text în care apare.
  După ✓ sau ✗ se trece automat la următoarea, iar 📍 arată unde e o propunere în document.
- **Adaugă ce a ratat AI-ul / tipuri noi:** adaugi entități lipsă sau creezi tipuri proprii
  (de ex. „proces biologic”). Sistemul caută imediat celelalte apariții ale termenului.

**La final, în modul Fișier:** export ca **JSON**, **CSV** sau **PDF adnotat** (evidențieri
reale, vizibile în orice cititor de PDF).

**Celelalte tab-uri:** Hartă semantică, Chestionar, Despre.

Tot ce face utilizatorul se salvează în `results/study/`:

| Fișier | Conține |
|---|---|
| `annotations_<ID>.jsonl` | Propunerile, deciziile, timpii și jurnalul acțiunilor |
| `feedback_<ID>.json` | Ce a învățat sistemul (termeni, tipuri noi) |
| `questionnaire_<ID>.json` | Răspunsurile la chestionar |

## Date

| Corpus | Tipuri de entități | Antrenare | Test | Sursă |
|---|---|---|---|---|
| **NCBI Disease** | boli | 692 abstracte | 100 abstracte | Doğan et al., 2014 |
| **BC5CDR** | boli, substanțe | 1.000 abstracte | 500 abstracte | Li et al., 2016 |
| **BioRED** | gene/proteine, boli, substanțe, organisme, mutații, linii celulare | 500 abstracte | 100 abstracte | Luo et al., 2022 |

Toate sunt corpusuri publice pentru cercetare, adnotate manual de experți, cu seturi de test
separate. Setul de test nu e folosit niciodată la antrenare. Nu folosim date de pacienți.

**BioRED** se descarcă de pe serverul NCBI. Dacă descărcarea automată nu merge, descărcați
manual `https://ftp.ncbi.nlm.nih.gov/pub/lu/BioRED/BIORED.zip` și puneți arhiva în
`data/biored/BIORED.zip` (fără dezarhivare).

**Ghidul de adnotare BioRED** definește ce e „corect” (de ex. virușii sunt organisme,
aminoacizii nu sunt substanțe, abrevierea și forma lungă se marchează separat).

## Modele

| Model | Ce este |
|---|---|
| `dictionary` | Baseline: cea mai lungă potrivire cu dicționarul construit din datele de antrenare |
| `crf` | Conditional Random Field pe etichete BIO; dă și **încrederea** pentru fiecare entitate |
| `combined` | Rulează CRF-ul BC5CDR și CRF-ul BioRED; pentru fiecare tip decide modelul „specialist” |
| `silver` | BC5CDR completat automat de modelul BioRED cu gene, organisme, mutații (*silver labels*), armonizat cu regulile BioRED (fără aminoacizi; proteinele-medicament devin gene), apoi un singur CRF pe ~1.500 de abstracte |
| `scispacy` (opțional) | Model preantrenat `en_ner_bc5cdr_md` |

De ce nu concatenăm direct BC5CDR cu BioRED: în BC5CDR genele și organismele nu sunt
adnotate, iar modelul ar învăța că nu sunt entități (adnotare parțială). Varianta `silver`
rezolvă asta, la fel cum au procedat autorii BioRED, care au pornit de la abstracte BC5CDR
pre-adnotate automat.

## Evaluare

```bash
python scripts/run_baselines.py --dataset bc5cdr
python scripts/run_baselines.py --dataset biored --models dictionary crf combined silver
python scripts/confidence_analysis.py --dataset bc5cdr
python scripts/make_test_cases.py --dataset bc5cdr
pytest
```

Rezultatele ajung în `results/<corpus>/`: `metrics.json`, `errors_<model>.csv` (fiecare
eroare cu categoria ei: limite greșite, marcaj fals, entitate ratată, tip greșit) și
`predictions_<model>.jsonl`.

### Rezultate (F1 pe setul de test)

**NCBI Disease și BC5CDR**

| Corpus | Dicționar | CRF |
|---|---|---|
| NCBI Disease | 0,684 | **0,778** |
| BC5CDR | 0,775 | **0,829** |

**BioRED (6 tipuri)**

| Model | F1 strict | F1 lenient |
|---|---|---|
| Dicționar | 0,543 | 0,588 |
| CRF | **0,760** | **0,836** |
| Combinat | 0,751 | 0,835 |
| Silver | *de completat* | *de completat* |

**CRF BioRED, pe tipuri (F1 strict)**

| Organism | Genă | Substanță | Boală | Mutație | Linie celulară |
|---|---|---|---|---|---|
| 0,958 | 0,764 | 0,751 | 0,707 | 0,678 | 0,514 |

**Observații**

- **Mutațiile** arată cel mai bine diferența dintre învățare și memorare: dicționarul are 0,02,
  CRF-ul 0,68, pentru că modelul învață *forma* termenului (de ex. L180M).
- **Modelul combinat** găsește mai multe entități (490 ratate față de 589), dar are mai multe
  marcaje false. Cauza e incompatibilitatea ghidurilor de adnotare: BC5CDR marchează
  aminoacizii și proteinele-medicament ca substanțe, BioRED nu.
- Multe erori (limite, genă vs. boală, virus vs. infecție) corespund cazurilor-limită din
  ghidul BioRED, adică exact situațiilor în care și omul are nevoie de judecată.

### Încrederea modelului e informativă (CRF, BC5CDR)

| Încredere | < 0,50 | 0,50–0,70 | 0,70–0,80 | 0,80–0,90 | 0,90–0,95 | ≥ 0,95 |
|---|---|---|---|---|---|---|
| Precizie | 0,39 | 0,56 | 0,62 | 0,71 | 0,81 | 0,96 |

Asta justifică experimentul principal: îi ajută pe oameni să vadă încrederea AI-ului?

## Studiul cu utilizatori

- **Material:** 8 abstracte scurte din setul de test BC5CDR, nevăzute de model la antrenare.
- **Condiții:** încrederea AI-ului afișată vs. ascunsă, în cadrul aceluiași participant.
  Participanții cu ID par văd încrederea la primele 4 abstracte, cei cu ID impar la ultimele 4.
- **După abstracte:** chestionarul din aplicație.
- **Analiză:**

```bash
python scripts/analyze_study.py
```

Scriptul compară condițiile: timp, F1-ul adnotării finale, **propuneri greșite acceptate**
(automation bias) și propuneri corecte respinse. Cu 4–6 participanți, concluziile sunt exploratorii.

## Cost, corectare și limite

- **Cost:** zero. Modelele rulează local, fără API extern; textul nu părăsește calculatorul.
- **Corectare și anulare:** orice propunere poate fi acceptată, respinsă sau editată; orice
  acțiune se anulează cu ↶; nimic nu se salvează înainte de „Gata”.
- **Limite:**
  - modelele au învățat din abstracte biomedicale în engleză;
  - PDF-urile scanate nu au text extractibil, iar textul cu erori de OCR (de ex. „ElA” în loc
    de „E1A”) încurcă modelele;
  - harta semantică arată apariții în aceeași propoziție, nu relații confirmate;
  - tipurile noi definite de utilizator sunt învățate ca dicționar (termeni exacți, fără sinonime).

## Structura

```
app.py                     interfața (Streamlit)
second_reader/
  data.py                  descărcare + citire format PubTator (NCBI, BC5CDR, BioRED)
  text.py                  tokenizare, propoziții, conversie entități <-> BIO
  evaluate.py              scoruri strict / lenient + categorii de erori
  feedback.py              învățarea din corecturi, tipuri definite de utilizator
  files.py                 citire PDF / Word / TXT, desen pe pagină, export PDF adnotat
  silver.py                completarea BC5CDR cu etichete „de argint”
  models/
    dictionary.py          baseline
    crf.py                 model principal, cu încredere
    combined.py            combinarea a două modele
    scispacy_model.py      model preantrenat (opțional)
scripts/
  run_baselines.py         antrenare + evaluare (dictionary, crf, combined, silver, scispacy)
  train_model.py           antrenează modelul pentru interfață
  confidence_analysis.py   calibrarea încrederii
  make_test_cases.py       cazurile de test
  analyze_study.py         analiza studiului cu utilizatori
tests/                     teste (pytest)
docs/                      capturi de ecran
data/  models/  articole/  generate local, nu se urcă pe git
results/                   metrici, erori, predicții (results/study/ nu se urcă pe git)
```

## Referințe

- Doğan, R. I., Leaman, R., & Lu, Z. (2014). NCBI disease corpus. *Journal of Biomedical Informatics*, 47, 1–10.
- Li, J. et al. (2016). BioCreative V CDR task corpus. *Database*, 2016, baw068.
- Luo, L., Lai, P. T., Wei, C. H., Arighi, C. N., & Lu, Z. (2022). BioRED: a rich biomedical relation extraction dataset. *Briefings in Bioinformatics*, 23(5).
