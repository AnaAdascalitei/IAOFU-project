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
| Sistemul învață din corecțiile utilizatorului | Termenii confirmați sunt propuși automat mai departe, cei respinși nu mai sunt propuși; se învață și corecturile de text (erori de OCR); tipuri noi de entități definite de utilizator |
| Hărți semantice vizualizează conținutul textului | Tab-ul „Hartă semantică”: entitățile legate prin apariția în aceeași propoziție |
| Măsoară încărcătura cognitivă, încrederea și utilitatea | Tab-ul „Chestionar” (NASA-TLX, încredere, utilitate) + timpul și acțiunile înregistrate |
| Eseu: Schimbă AI modul în care citim? | Eseul final |

## Instalare

```bash
pip install -r requirements.txt
```

Python 3.10+ și Streamlit 1.50 sau mai nou. Corpusurile BC5CDR și NCBI Disease se descarcă
automat la prima rulare în `data/`; pentru BioRED, vezi secțiunea [Date](#date).

Dacă în locul paginii PDF apare mesajul că lipsește `streamlit-image-coordinates`, instalați
pachetul cu același Python cu care porniți aplicația; fără el, pagina rămâne o imagine pe care
nu se poate da clic.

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
- **Acceptă automat repetările**: după ce confirmi un termen, celelalte apariții ale lui se
  acceptă singure, iar pe paginile următoare vin deja acceptate. Oprit întotdeauna în modul
  Studiu, ca fiecare decizie să fie a participantului.
- **Corectează automat textul**: corecturile de text învățate se aplică singure pe paginile noi.
- **Ce a învățat de la tine**: termenii confirmați, cei blocați și lista corecturilor de text,
  fiecare cu butonul ei de ștergere.

**Ecranul de adnotare**

- **Stânga:** documentul. La PDF apare pagina originală, cu propunerile desenate pe ea:
  contur = nedecis, fundal = confirmat, chenar galben = propunerea curentă. Un **clic pe o
  casetă** deschide propunerea în panoul din dreapta, în fila ei.
- **Dreapta:** propunerile, grupate în trei file: **De decis**, **Acceptate**, **Respinse**.
  Fiecare card are textul, tipul, încrederea și fragmentul în care apare. După Accept sau
  Resping se trece automat la următoarea, iar butonul „Arată” o caută în document.
  **Corectez** schimbă textul sau tipul; propunerea rămâne în „De decis” până la un verdict.
- **Adaugă ce a ratat AI-ul / tipuri noi:** adaugi entități lipsă sau creezi tipuri proprii
  (de ex. „proces biologic”). Sistemul caută imediat celelalte apariții ale termenului.
  Dacă textul adăugat conține un marcaj existent („adenovirus” în „adenovirus type 2”),
  marcajul acela e extins.
- **Navigare:** „← Pagina anterioară”, „Sari peste” și „Termină acum”. O pagină la care te
  întorci își păstrează deciziile, iar un articol redeschis mai târziu revine exact cum l-ai
  lăsat (butonul „Începe de la zero” cere din nou propunerile AI-ului).

**Textul extras din pagină: verifică și corectează** (sub pagina PDF)

- fila **Text colorat** arată cum a citit aplicația pagina;
- fila **Corectează** permite editarea liberă a textului, înlocuiri peste tot
  („ElA” → „E1A”, opțional și pe paginile următoare) și lipirea cuvintelor despărțite la capăt
  de rând („dif- fer” → „differ”);
- marcajele de pe pagina PDF se mută odată cu textul, iar „Propune din nou pe textul corectat”
  cere o nouă analiză, păstrând deciziile deja luate;
- corecturile se învață: o înlocuire devine regulă și se aplică singură pe paginile noi,
  înainte ca AI-ul să citească textul. Se învață doar corecturile care conțin cifre sau
  majuscule, adică erorile de OCR, nu cuvintele obișnuite.

Variantele de OCR ale aceluiași termen (`E1A`, `ElA`, `EIA`) sunt tratate ca un singur termen
la acceptare, la respingere și la căutare.

**Mod focus** (butonul de lângă legendă): rămân doar articolul și propunerile, pe tot ecranul.
Bara laterală, antetul și tab-urile dispar, iar browserul trece pe ecran complet. Focusul
rămâne activ de la o pagină la alta. Ieși cu **Esc** sau cu „Ieși din focus”.

**La final, în modul Fișier:** export ca **JSON**, **CSV** (cu pagina, originea și încrederea
AI-ului) sau **PDF adnotat**. În PDF culoarea arată tipul entității, iar forma marcajului arată
originea: evidențiere = propusă de AI și acceptată, + subliniere = corectată de om, + chenar =
adăugată de om. Un clic pe marcaj deschide o notă cu tipul, originea și încrederea, iar prima
pagină e o legendă cu totalurile și lista adnotărilor. Propunerile respinse nu apar.

**Celelalte tab-uri:** Hartă semantică, Chestionar, Despre.

Tot ce face utilizatorul se salvează în `results/study/`:

| Fișier | Conține |
|---|---|
| `annotations_<ID>.jsonl` | Propunerile, deciziile, timpii și jurnalul acțiunilor |
| `feedback_<ID>.json` | Ce a învățat sistemul (termeni confirmați și blocați, corecturi de text, tipuri noi) |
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
python scripts/simulate_learning.py --dataset bc5cdr   # efectul buclei de învățare (~30 s)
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
| **Silver** | **0,769** | **0,840** |

Silver e modelul ales pentru lucrul pe articole reale și e și cel mai bun pe test. Setul lui de
antrenare: 500 de abstracte BioRED plus 878 de abstracte BC5CDR completate automat (4.140 de
entități adăugate de modelul BioRED, 114 substanțe reclasificate ca gene, 25 de aminoacizi scoși).

**Pe tipuri (F1 strict, setul de test BioRED)**

| Model | Organism | Genă | Substanță | Boală | Mutație | Linie celulară |
|---|---|---|---|---|---|---|
| CRF BioRED | 0,958 | **0,764** | 0,751 | 0,707 | **0,678** | **0,514** |
| Silver | **0,959** | 0,757 | **0,767** | **0,742** | 0,662 | 0,441 |

**Observații**

- **Mutațiile** arată cel mai bine diferența dintre învățare și memorare: dicționarul are 0,02,
  CRF-ul 0,68, pentru că modelul învață *forma* termenului (de ex. L180M).
- **Modelul combinat** găsește mai multe entități (490 ratate față de 589), dar are mai multe
  marcaje false. Cauza e incompatibilitatea ghidurilor de adnotare: BC5CDR marchează
  aminoacizii și proteinele-medicament ca substanțe, BioRED nu.
- **Silver** câștigă exact la tipurile pe care le aduce BC5CDR: boli (0,707 → 0,742) și
  substanțe (0,751 → 0,767). Pierde puțin la gene, mutații și linii celulare, pentru că
  acestea sunt diluate de abstractele completate automat. Liniile celulare au doar 125 de
  entități la antrenare și 50 la test, deci cifra lor e instabilă.
- Multe erori (limite, genă vs. boală, virus vs. infecție) corespund cazurilor-limită din
  ghidul BioRED, adică exact situațiilor în care și omul are nevoie de judecată.

### Încrederea modelului e informativă (CRF, BC5CDR)

| Încredere | < 0,50 | 0,50–0,70 | 0,70–0,80 | 0,80–0,90 | 0,90–0,95 | ≥ 0,95 |
|---|---|---|---|---|---|---|
| Precizie | 0,39 | 0,56 | 0,62 | 0,71 | 0,81 | 0,96 |

Asta justifică experimentul principal: îi ajută pe oameni să vadă încrederea AI-ului?

### Efectul buclei de învățare (simulare, BC5CDR)

`simulate_learning.py` parcurge cele 500 de abstracte de test cu un adnotator simulat care ia
mereu decizia corectă (adnotarea experților), deci măsoară cel mai bun caz.

| Variantă | F1 | Corecturi / abstract |
|---|---|---|
| Fără memorie | 0,829 | 5,07 |
| Cu memorie (blocare după 1 respingere) | 0,834 | 4,90 |

Memoria scade corecturile cu 3,4% și entitățile de adăugat manual cu 6,5%. Propunerile venite
din memorie sunt corecte doar în 62% din cazuri, sub model (87%): pe abstracte variate modelul
știe deja termenii frecvenți, iar memoria ajută mai ales la termeni noi și la tipurile definite
de utilizator.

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
- **Corectare și anulare:** orice propunere poate fi acceptată, respinsă sau editată, iar
  deciziile se pot schimba oricând din filele „Acceptate” și „Respinse”. „Anulează” dă înapoi
  atât decizia, cât și ce a învățat sistemul din ea. Adnotarea paginii intră în export la
  „Gata” sau „Termină acum”, dar memoria se salvează după fiecare decizie.
- **Limite:**
  - modelele au învățat din abstracte biomedicale în engleză;
  - PDF-urile scanate nu au text extractibil; textul cu erori de OCR (de ex. „ElA” în loc de
    „E1A”) încurcă modelele, dar poate fi corectat din interfață, iar corecturile se învață;
  - o corectură de text învățată se aplică peste tot, deci lista ei trebuie verificată;
  - încrederea e calibrată pe abstracte biomedicale; pe articole din alt domeniu, scorurile mari
    nu mai înseamnă propuneri corecte;
  - harta semantică arată apariții în aceeași propoziție, nu relații confirmate;
  - tipurile noi definite de utilizator sunt învățate ca dicționar (termeni exacți, fără sinonime).

## Structura

```
app.py                     interfața (Streamlit)
.streamlit/config.toml     tema aplicației
second_reader/
  ui.py                    antetul, navigarea, bucățile de HTML refolosite
  style.css                stilul interfeței
  textfix.py               corectarea textului extras și mutarea marcajelor
  data.py                  descărcare + citire format PubTator (NCBI, BC5CDR, BioRED)
  text.py                  tokenizare, propoziții, conversie entități <-> BIO
  evaluate.py              scoruri strict / lenient + categorii de erori
  feedback.py              învățarea din corecturi (termeni, text, tipuri noi)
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
  simulate_learning.py     simularea buclei „omul corectează, sistemul învață”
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