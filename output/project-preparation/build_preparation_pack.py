from pathlib import Path
from xml.sax.saxutils import escape
import json
import sqlite3

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Preformatted

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/pdf/six-credit-project-preparation.pdf'
FONT_DIR = Path('/Users/jinhenglin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/pdfjs-dist/standard_fonts')
for name, filename in [('Helvetica','LiberationSans-Regular.ttf'), ('Helvetica-Bold','LiberationSans-Bold.ttf'), ('Helvetica-Oblique','LiberationSans-Italic.ttf'), ('Helvetica-BoldOblique','LiberationSans-BoldItalic.ttf')]:
    pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / filename)))
pdfmetrics.registerFontFamily('Helvetica', normal='Helvetica', bold='Helvetica-Bold', italic='Helvetica-Oblique', boldItalic='Helvetica-BoldOblique')
pdfmetrics.registerFont(TTFont('Courier', '/Users/jinhenglin/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/Resources/fonts/truetype/DejaVuSansMono.ttf'))
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name='Title2', fontName='Helvetica-Bold', fontSize=24, leading=28, textColor=colors.HexColor('#123d58'), spaceAfter=14))
styles.add(ParagraphStyle(name='Sub2', fontName='Helvetica-Bold', fontSize=12, leading=15, textColor=colors.HexColor('#156f7b'), spaceBefore=11, spaceAfter=5))
styles.add(ParagraphStyle(name='Body2', fontName='Helvetica', fontSize=10, leading=14, spaceAfter=7))
styles.add(ParagraphStyle(name='Small2', fontName='Helvetica', fontSize=8, leading=11, textColor=colors.HexColor('#52616b'), spaceAfter=5))
styles.add(ParagraphStyle(name='Code2', fontName='Courier', fontSize=8.3, leading=11, backColor=colors.HexColor('#eef4f5'), borderPadding=8, spaceAfter=8))
story = []

def p(text, style='Body2'):
    story.append(Paragraph(text, styles[style]))

def h(text):
    p(text, 'Sub2')

def page(title, subtitle):
    if story:
        story.append(PageBreak())
    p(title, 'Title2')
    p(subtitle, 'Small2')

def bullets(items):
    for text in items:
        p('&#8226; ' + text)

def table(rows, widths):
    cells = [[Paragraph(str(c), styles['Body2']) for c in row] for row in rows]
    t = Table(cells, colWidths=widths, hAlign='LEFT')
    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2eef1')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('LINEBELOW', (0,0), (-1,0), .7, colors.HexColor('#a8c4cb')),
        ('LINEBELOW', (0,1), (-1,-1), .3, colors.HexColor('#dbe4e8')),
        ('LEFTPADDING',(0,0),(-1,-1),7), ('RIGHTPADDING',(0,0),(-1,-1),7),
        ('TOPPADDING',(0,0),(-1,-1),6), ('BOTTOMPADDING',(0,0),(-1,-1),4),
    ]))
    story.append(t)

page('Your 6 credit project preparation', 'Scripting Languages and Foundations of Computational Linguistics | Prepared 25 November 2026')
p('You have <b>two separate project obligations</b>. For Scripting Languages, the 6-credit version adds a project to the exam. For Computational Linguistics, everyone completes a project; your version adds a substantial linguistic or digital humanities extension.')
table([
    ['Course', 'What you must prepare', 'Deadline in the slides'],
    ['Scripting Languages', 'Exam: 2/3 of grade. Project: 1/3. Submit an executed notebook, data or a data link, and one paragraph declaring AI use.', 'First week of January 2027; exact date on Toledo.'],
    ['Computational Linguistics', 'No exam. Project: two models from different paradigms, a separate baseline, evaluation and error analysis, plus your 6-credit extension.', 'Tuesday 12 January 2027. Submission time is not given.'],
], [100, 275, 120])
p('Requirements: [SL1, SL5, SL8, CL1, CL5]. Dates reflect the available course slides; check Toledo for updated announcements and upload instructions.', 'Small2')
h('Collect these before committing to a topic')
bullets([
    '<b>From Toledo:</b> full briefs and rubrics, exact deadlines and times, submission locations, provided datasets and data dictionaries, practical notebooks and solutions.',
    '<b>For Scripting:</b> the exact January date, full marking criteria, exam date and permitted tools. Project AI disclosure does not establish the exam AI rules.',
    '<b>For Computational Linguistics:</b> the provided toxic-comment dataset and label definitions, any required split files, detailed marking criteria, and any further guidance on the 6-credit extension.',
    '<b>If sharing a topic across courses:</b> ask whether reuse of data or code is permitted. Plan distinct questions and deliverables until that is settled.',
])
h('Start with a small working result')
p('Within your first study sessions, load a candidate dataset, explain what one row represents, check missing values and labels, and write one answerable question per course. For Computational Linguistics, choose your two paradigms and extension route before investing in implementation.')
p('Pages 2-8 explain the requirements and skills. Page 9 gives a suggested calendar. Pages 10-11 contain practice and submission checks. Page 12 links the source materials. The companion worksheet is editable.', 'Small2')

page('Scripting Languages project', 'Confirmed requirements and a proposed notebook structure | Sources: SL1, SL5, SL8')
h('What counts as the extra work')
p('Independently apply course techniques to a dataset or research question. The offered routes are exploratory analysis of provided word ratings, exploratory analysis of your own data, or another research application such as a corpus, artworks, or traffic data. No submission results in NA for the 6-credit course.')
table([
 ['Marking category', '/20', 'Evidence to prepare'],
 ['Goal and data', '2', 'A focused question, source, unit of analysis and variable definitions.'],
 ['Data preparation', '3', 'Missing-value, type and duplicate checks; justified cleaning decisions.'],
 ['Programming', '7', 'Readable code demonstrating functions, files, classes, regex and anticipated errors where appropriate.'],
 ['Results and presentation', '4', 'Readable tables and plots, explanations and a direct answer to the question.'],
 ['Depth and ambition', '4', 'Checks of results, an original data contribution or useful work beyond the practicals.'],
], [140,40,315])
p('The slides describe a complete, correct, tidy project as approximately 13-14/20 and identify checked results, own data and techniques beyond the practicals as ways to go further. This is guidance, not a guaranteed mark. The full rubric is on Toledo.', 'Small2')
h('Suggested notebook order')
bullets([
 '1. Research question and why it is interesting; 2. data source and dictionary; 3. imports and relative paths; 4. loading and validation.',
 '5. Cleaning with before/after row counts; 6. reusable functions and any useful class; 7. exploratory tables and plots; 8. checks and sensitivity analysis.',
 '9. Findings and limitations; 10. AI-use paragraph and references. Run from a fresh kernel, top to bottom, and retain outputs.',
])
h('A manageable example using word ratings')
p('If the provided dataset contains the required variables: ask whether word length is associated with a rating, and whether the pattern differs by part of speech. Prepare a scatterplot, grouped summaries, counts and missingness checks. Compare results before and after a justified cleaning choice. A correlation describes association; it does not explain why the ratings differ. Inspect the real column definitions before choosing the question.')

page('Python skills you need', 'Learning sheet and readiness checks | Course materials: SL2-SL6')
table([
 ['Concept', 'What to understand', 'Try without copying'],
 ['Values and sequences', 'Types determine valid operations. Strings are immutable; lists can change. Indexing selects an item; slicing selects a range.', 'Clean a list of word forms without modifying the original list.'],
 ['Conditions and loops', 'A condition controls whether code runs. A loop repeats work. Indentation defines the block; off-by-one errors change results.', 'Skip empty rows, count valid observations, and explain the counter.'],
 ['Functions', 'Parameters are inputs; return gives a result to the caller. print displays a value. Local variables belong to a function call.', 'Write a function returning a normalized count; define the zero-denominator behavior.'],
 ['Dictionaries and tuples', 'A dictionary maps keys to values. Use it for frequencies or lookups. A tuple groups a fixed sequence of values.', 'Count words and return the five most frequent with their counts.'],
 ['Files and modules', 'Relative paths depend on the working directory. Text needs the right encoding. Imports reuse code. Opening with w overwrites.', 'Read two UTF-8 files, combine their counts and save a summary.'],
 ['Classes', 'A class defines attributes and methods. An instance has its own state; self refers to that instance.', 'Explain a small Text class with text and word_count; distinguish instance state from shared state.'],
], [98,217,180])
h('How to study these topics')
p('For each lecture: re-run its code-along notebook, complete the core practical exercises, then solve a related task from a blank cell. Predict outputs before running code. When something fails, state the exception, the cause and the smallest correction. Use challenge exercises after the core skills are reliable.')
h('Exam preparation remains necessary')
p('The Scripting exam tests writing, reading, explaining and fixing code in a notebook. Practise all four skills. Complete the two recommended assignments and the mock exam when available; these do not replace the project. Get the final exam format and AI rules from Toledo [SL1].')
p('Readiness target: explain every variable, branch and transformation in your project, and reproduce a small part independently. Correct library calls are not sufficient if you cannot explain what they compute.')

page('Data and text analysis skills', 'Preparation for the Scripting project | SL5, SL7, SL8 plus suggested practice')
h('From raw files to a trustworthy result')
bullets([
 '<b>Define the row:</b> a word, rating, document or artwork? Identify a stable ID and the meaning of every column. Do not treat repeated ratings as independent words.',
 '<b>Validate before cleaning:</b> record shape, types, missingness, duplicate IDs, impossible values and category frequencies. Preserve raw inputs and explain exclusions.',
 '<b>Summarize:</b> calculate counts, mean or median, and spread. Compare group sizes. Rates and proportions often allow fairer comparisons than raw counts.',
 '<b>Visualize:</b> use a histogram for a distribution, a scatterplot for two numeric variables, and a bar chart for category counts. Label units, axes, sample sizes and missing-data handling.',
 '<b>Check:</b> inspect a sample of cleaned rows manually, confirm totals, compare against a simple calculation, and see whether one reasonable preprocessing change alters your conclusion.',
])
h('Text processing distinctions')
p('<b>Tokenization</b> divides text into units. Whitespace splitting leaves punctuation attached and can mishandle contractions. <b>Sentence detection</b> is difficult because a period can end a sentence or mark an abbreviation. <b>Lemmatization</b> groups forms under a lemma; it can remove distinctions useful for a research question. State which choices you make and why.')
p('<b>Regex</b> describes character patterns. Use raw strings such as r"\\bcat\\b". search finds a match anywhere; match checks the start; findall collects matches; finditer also exposes their locations; sub replaces matches. Extracting a date-shaped string does not prove that it is a valid calendar date.')
p('<b>Exceptions</b> identify failures. Catch expected errors specifically, record the affected input and preserve enough information to diagnose it. Silently skipping errors can change your dataset and findings.')
h('Mini task before your real project')
p('Take a small text file. Count tokens and types; extract dates; normalize case; export a frequency table. Explain whether punctuation and numbers count as words. Try an empty file, an unusual character and an invalid date. Show the effect of changing one preprocessing rule.')
p('The SL8 slides say tabular-data and visualization tools follow in the next two lectures. Those lecture materials are not in this course library snapshot. Collect them and their practical notebooks on Toledo before relying on a particular taught workflow.', 'Small2')

page('Computational Linguistics project', 'Confirmed project scope | Sources: CL1 and CL5, printed slides 34-36')
h('The required comparison')
p('Design, implement and evaluate an NLP application or computational linguistic research question. Build <b>two models from two different paradigms</b> chosen from symbolic, statistical and neural. Include a <b>separate simple baseline</b>. Both models must be trained or written by you, use the same data and be compared with the same metrics.')
table([
 ['Component', 'Manageable example', 'Why it belongs'],
 ['Baseline', 'Always predict the training-set majority class.', 'Shows what an uninformed system achieves.'],
 ['Model A: symbolic', 'A documented set of lexical rules, perhaps with explicit negation or quotation rules.', 'Human-written decisions expose assumptions directly.'],
 ['Model B: statistical', 'Bag-of-words or TF-IDF features with logistic regression, trained on the training split.', 'Weights are estimated from labeled examples.'],
 ['6-credit extension', 'A linguistic comparison of negation, quotation, explicit versus implicit hostility, or other task-relevant phenomena.', 'Connects performance differences to language.'],
], [100,238,157])
p('This is a proposed design, not an approved topic. TF-IDF plus logistic regression and TF-IDF plus Naive Bayes would both be statistical models and would not satisfy the two-paradigm requirement. A tiny rule model can be distinct from a majority baseline, but keep their roles explicit.')
h('Dataset and submission')
p('Use the provided toxic-comment dataset or choose another dataset, such as emotion, topics, sarcasm, POS, NER, spam or another language. Submit a notebook that runs and has saved outputs; a separate report is optional. Include a comparative discussion of performance and interpretability. Declare generative AI use; you remain responsible for the code and claims.')
h('Choose scope before architecture')
p('First inspect the labels: binary, multiclass and multilabel tasks need different evaluation setups. A list of toxicity labels may allow several labels per comment. Do not silently convert this into binary classification. If simplifying the supplied task, check whether that scope is accepted. The slides do not require you to train a large language model.')

page('Evaluation you must understand', 'Learning sheet and suggested protocol | CL2, CL3 and project requirements in CL5')
h('Train, development and test have different jobs')
p('<b>Training:</b> learn model weights and corpus-derived features. <b>Development:</b> choose rules, vocabulary settings, thresholds and hyperparameters. <b>Test:</b> one final evaluation after decisions are frozen. If no official split is provided, choose and record one fixed split before experimentation. Any split percentages are your design choice, not a stated course requirement.')
p('Fit the vectorizer and any scaling or feature selection on training data only, then transform development and test data. Remove duplicate leakage and consider grouping by author, thread or document when relevant. Store split IDs and seeds so you can reproduce the comparison.')
h('Metrics with a worked binary example')
p('Let the target class be toxic. Suppose TP=30, FP=10, FN=20 and TN=140. There are 200 examples and 50 are toxic. The classifier predicts toxic for 40 examples.')
table([
 ['Measure', 'Calculation', 'Meaning'],
 ['Precision', '30 / (30 + 10) = 0.75', 'Of predicted toxic comments, 75% are truly toxic.'],
 ['Recall', '30 / (30 + 20) = 0.60', 'The classifier finds 60% of the toxic comments.'],
 ['F1', '2 x 0.75 x 0.60 / 1.35 = 0.667', 'Balances precision and recall.'],
 ['Accuracy', '(30 + 140) / 200 = 0.85', 'Overall proportion correct.'],
], [90,205,200])
p('An always-non-toxic classifier has 150/200 = 75% accuracy here but zero toxic recall. Specify the positive label and report per-class metrics and supports. Macro-F1 averages class F1 values equally; it helps reveal weak minority-class performance. For multilabel data, specify the labelwise metrics and averaging method.')
h('A clean final evaluation sequence')
bullets([
 'Develop on train/dev; choose your primary metric and freeze both models and all thresholds.',
 'Run baseline and both models on the held-out test data in one final evaluation stage. Save metrics, predictions and a confusion matrix.',
 'Inspect concrete test errors for the required final discussion. Use development errors for earlier model improvements. Do not retune after inspecting test errors.',
 'State test size and uncertainty. Repeated dev splits or seeds can assess stability before the final test. Small score differences may not establish a reliable improvement.',
])

page('Make the 6 credit extension concrete', 'Choose one required route | CL5 permits either linguistic interpretability or digital humanities application')
h('Route A: deeper linguistic interpretability')
p('Ask <b>what linguistic evidence each model uses, where it succeeds, and where it fails</b>. Define a small set of phenomena before the final test. For toxic comments, candidates include negation, quoted insults, implicit hostility, identity references and nonstandard spelling. Adapt the categories to the actual task.')
bullets([
 '<b>Operationalize:</b> write inclusion rules and examples for each category. Allow overlap where appropriate. Use development data to refine the annotation guide.',
 '<b>Explain mechanisms:</b> show which symbolic rules fire. For a linear classifier, inspect influential features and, if implemented, their contributions to individual predictions. A large coefficient is an association within this model, not a causal explanation.',
 '<b>Compare behavior:</b> tabulate errors and correct decisions by category, with denominators. Compare models on the same examples. Choose a transparent sample; a suggested 30-50 errors is a planning target, not a mandated sample size.',
 '<b>Test explanations:</b> a small development-set contrast such as an explicit insult versus a quotation can probe a hypothesis. Report changed predictions. Artificial contrasts do not establish population performance.',
 '<b>Conclude carefully:</b> identify supported linguistic patterns, ambiguous labels and limits of the feature representation. Include real test examples in the final error discussion without using them for further tuning.',
])
h('Route B: thorough digital humanities discussion')
p('Start from a humanities question, identify the linguistic construct being measured, and explain how predictions would support a research claim. For example, emotion labels in historical texts may differ from modern annotators\' categories. Genre, period, OCR quality and corpus selection can distort the apparent pattern.')
p('Prepare a construct definition, corpus context, close-reading examples, a validation sample and a sensitivity check. Explain how classification errors propagate into document-level or period-level counts. Discuss what a researcher could conclude and what would require additional evidence. A generic paragraph saying that NLP is useful for humanities is not a thorough application discussion.')
h('Suggested evidence package for either route')
p('One explicit research subquestion; category or construct definitions; a table of supporting results; several analyzed examples; and a conclusion tied to those outputs. These are proposed ways to make the extension substantial; the slides give no fixed word count or extra-model requirement.')

page('Choose a topic and study efficiently', 'Proposed topic routes and an ordered reading path')
table([
 ['Route', 'Scripting Languages', 'Computational Linguistics'],
 ['Provided data', 'Word-rating exploration with two focused questions and checked summaries.', 'Provided toxicity data; majority baseline, symbolic rules and statistical classifier; linguistic extension.'],
 ['Humanities corpus', 'Corpus construction, metadata checks, tokenization, normalized counts and comparison.', 'A labeled classification task on a suitable corpus; two paradigms; thorough humanities validation.'],
 ['Your own dataset', 'Exploration of a well-documented dataset you can legally access and finish cleaning.', 'Use only if labels, sample size, split strategy and evaluation are feasible.'],
], [92,200,203])
p('The provided-data route is a practical starting point because the course explicitly offers those datasets. Actual files, labels, size and license still need checking on Toledo. For each course, favor a question you can answer clearly over adding many techniques without interpretation.')
h('Read and practise in this order')
bullets([
 '<b>1. Scripting foundations:</b> SL2 values, strings and lists; SL3 conditions and repetition; SL4 functions, dictionaries and tuples. Reproduce the core practicals.',
 '<b>2. Reliable data handling:</b> SL5 files, paths and modules; SL6 classes; SL7 text processing and exceptions; SL8 regex. Then collect the forthcoming tabular-data and visualization materials.',
 '<b>3. Computational Linguistics essentials:</b> CL2 supervised learning, features, Naive Bayes and evaluation; the evaluation material also appears in CL3. Learn baselines and leakage before tuning a model.',
 '<b>4. Representations:</b> CL3 language models and word meaning. Distinguish counts, embeddings and contextual representations; understand cosine similarity and why representations lose information.',
 '<b>5. Broader model context:</b> CL4 sentence architectures and attention; CL5 translation and the project brief; CL7 pretraining, finetuning and in-context learning. Read more deeply where your chosen model or interpretation needs it.',
])
h('What to explain about a model')
p('State its inputs, representation, output labels, learned parameters or written rules, training objective and prediction rule. Explain what it ignores. A bag-of-words classifier loses word order; a symbolic rule has explicit coverage limits; a neural representation can encode context but is harder to interpret directly.')
p('The materials include lecture recordings and timestamped transcripts. Use transcripts to find an explanation, then check important requirements against the original slides and current Toledo brief. Sources and local links are on page 12.')

page('Work plan through January', 'Suggested milestones from 25 November 2026 | Adjust effort to your other courses')
table([
 ['When', 'Work to finish', 'Visible evidence'],
 ['25-29 November', 'Collect Toledo briefs and data; decide one question per course; choose CL paradigms and extension.', 'Completed worksheet, data dictionary, a small load-and-check notebook.'],
 ['30 November-6 December', 'Practise Python gaps; finish data audits; create fixed CL splits and a baseline.', 'Missingness and duplicate summary; recorded split IDs; baseline dev metrics.'],
 ['7-13 December', 'Complete Scripting cleaning and main exploration. Write/train both CL models.', 'Scripting tables and plots; both models evaluated on development data.'],
 ['14-20 December', 'Check Scripting findings. Diagnose CL development errors and implement the extension evidence plan.', 'Reproducible Scripting draft; development comparison and annotation guide.'],
 ['21-27 December', 'Finish Scripting narrative and AI disclosure. Freeze CL design when ready.', 'Scripting notebook runs cleanly; CL settings and final-test plan recorded.'],
 ['28 December-3 January', 'Final Scripting checks and upload by its actual Toledo deadline. Reserve time for upload problems.', 'Saved outputs, accessible data, complete package and submission receipt.'],
 ['4-10 January', 'Run final CL test once after model freeze. Complete test error analysis and 6-credit discussion.', 'Final metrics, examples and supported interpretation; notebook rerun verified.'],
 ['11-12 January', 'Check CL deliverables and submit before the official time on 12 January.', 'Saved outputs, AI disclosure, data access instructions and receipt.'],
], [107,233,155])
p('The week ranges are planning suggestions. They do not define the Scripting deadline. Read its exact date before treating any milestone as safe. Put the Scripting exam date and practice sessions into your calendar separately.', 'Small2')
h('A repeatable study session')
p('Spend a short block recalling a concept without notes, a longer block implementing one concrete step, and a final block checking outputs and recording decisions. End with the next small task written down. Keep one log of preprocessing choices, model settings and AI assistance so the final narrative can be verified.')

page('Practice before the project', 'Original exercises with answer guidance | These are study tasks, not assessed submissions')
h('1. Predict and explain Python behavior')
story.append(Preformatted('a = ["cat", "dog"]\nb = a\nb.append("bird")\nprint(a)\n\ns = "Cat"\ns.lower()\nprint(s)', styles['Code2']))
p('<b>Answer:</b> a prints ["cat", "dog", "bird"] because both names refer to the same mutable list. s prints "Cat" because lower returns a new string. Assign s = s.lower() if you want that name to refer to the lowercase result.')
h('2. Implement a robust rate function')
p('Write a function giving occurrences per 1,000 tokens. Decide what happens when token count is zero. Check counts 10/200 and 0/0. <b>Answer:</b> 10/200 x 1,000 = 50. For zero tokens, raise a specific error or return an explicit missing result; do not silently interpret an undefined rate as zero.')
h('3. Diagnose a regex result')
p('A pattern extracts 31/02/2026. Does that prove there is a real date? <b>Answer:</b> no. Matching the character structure and validating the calendar are separate tasks. Check real dates with a date parser after extraction and decide how to record failures.')
h('4. Spot three experimental problems')
p('A student fits TF-IDF on all comments, tries many settings on the test split, and compares logistic regression with Naive Bayes as the two required models. <b>Answer:</b> feature fitting leaks test information; tuning on test invalidates the final estimate; both models are statistical and do not provide different paradigms.')
h('5. Compute and interpret a result')
p('In a binary task, TP=8, FP=2, FN=12 and TN=78. <b>Answer:</b> precision=0.8; recall=0.4; F1=0.533; accuracy=0.86. The model misses 60% of positives. Compare with an always-negative baseline: 80% accuracy and zero positive recall.')
h('6. Turn a vague extension into evidence')
p('Replace "the statistical model understands context better" with a testable statement. <b>Example answer:</b> define a negation category on dev data; compare both models on the same annotated cases; report correct/total counts and examples; explain which features or rules could produce the difference. If data are sparse, report that limit instead of a broad claim.')
h('7. Explain a negative finding')
p('Your more complex model fails to beat the baseline. <b>Answer:</b> retain the result, check implementation and label handling, examine development errors and explain the limitation. The value of the project includes sound comparison and interpretation; inventing an improvement undermines both.')

page('Submission and information checklist', 'Use alongside the editable worksheet | Requirements: SL8 and CL5; workflow checks are suggestions')
h('Scripting Languages')
bullets([
 '[ ] Exact Toledo date, time and upload format recorded; full rubric reviewed.',
 '[ ] Notebook answers a focused question and explains the data, cleaning and analysis.',
 '[ ] Programming choices are readable and justified; results checked against examples or another simple calculation.',
 '[ ] Kernel restarted and notebook run from top to bottom; outputs retained; relative paths work.',
 '[ ] Data included or an accessible source link supplied; one-paragraph AI-use statement included.',
 '[ ] Upload complete and receipt saved. Exam preparation scheduled separately.',
])
h('Computational Linguistics')
bullets([
 '[ ] Task and labels defined; train/dev/test split fixed; test kept out of model selection.',
 '[ ] Separate simple baseline plus two models from different paradigms, written/trained by you.',
 '[ ] Models compared on the same split and metrics; all choices made on development data.',
 '[ ] Final held-out evaluation completed; concrete test errors analyzed without further test-driven tuning.',
 '[ ] Performance and interpretability compared; each discussion claim points to notebook evidence.',
 '[ ] Either deeper linguistic interpretability or thorough DH application developed with concrete evidence.',
 '[ ] Runnable notebook has saved outputs; AI use declared; optional report agrees with the notebook.',
 '[ ] Toledo submission time checked; uploaded by Tuesday 12 January 2027 and receipt saved.',
])
h('AI disclosure template to adapt truthfully')
p('"I used [tool/model] for [specific tasks, such as explaining a concept, suggesting code or debugging]. I checked the assistance by [specific checks]. [Identify sections/code substantially assisted]. The research decisions, interpretation and final verification are my responsibility. [State any data shared with the tool if relevant]."')
p('Record what you actually used. If AI helped plan or structure this work, include that assistance when describing your use. You still need to understand and verify every submitted line and claim. Project permission does not establish exam permission.')

page('Course sources and reading map', 'Original local materials | PDF page numbers count every page, including repeated slide builds')
p('Click a source title to open its local PDF. Printed slide labels can differ from PDF page numbers because the PDFs include incremental builds. Requirement summaries use original slides; topic examples and the proposed schedule are study guidance.')
conn = sqlite3.connect(f'file:{ROOT / "library/library.sqlite3"}?mode=ro', uri=True)
source_specs = [
 ('SL1','29e5c897e2be41babb455bf78648395c','Scripting introduction','PDF pp. 13-14; printed 12-13: weighting and exam'),
 ('SL2','81fe0a1c913948c3afc462376f64a801','Values, variables, strings and lists','Types, sequences and mutability'),
 ('SL3','2df7df7d175044778113742cf26c4a8f','Conditions and repetition','Branching and loops'),
 ('SL4','a3ecbbfd468c40d79716c30f4e36a39a','Functions, dictionaries and tuples','Reusable code and mappings'),
 ('SL5','f76bf3e5c30b4931a82a6dda9470a2b1','Files, paths and modules','PDF pp. 33-34; printed 29-30: project and grading'),
 ('SL6','41f74322dc734244af06ce4b0b36e9a2','Object oriented programming','Classes, methods and instances'),
 ('SL7','5c059c563c1b4facbc4d5a56746c09a0','Text processing and exceptions','Tokenization, normalization and error handling'),
 ('SL8','4f037e92ed2a48d9b61c5211c93e1014','Regular expressions','PDF pp. 30-31: submission, deadline and rubric'),
 ('CL1','6cd07e90459b48328a04f7366e5ba387','Computational Linguistics introduction','PDF p. 16; printed 14: no exam, final project'),
 ('CL2','67ddb4de6bb24ad0a0c20cda96940cdc','Probability and machine learning','Supervised learning and evaluation; follows lecture 1 continuation'),
 ('CL3','d7e61f1ea17b4c2eac57033a26b82618','Language models and word meaning','Evaluation and language modeling; continued in the next folder'),
 ('CL3b','ad949709f0b940bcb55e2c6b04985969','Language models continued','Embeddings and neural network basics'),
 ('CL4','3acecfd8040345278102abc1f790cab6','Neural sentence architectures','Recurrent networks, attention and transformers'),
 ('CL5','d85356b506dd44d78594f1bafc54fcf7','Machine translation and project brief','PDF pp. 63-65; printed 34-36: all project requirements'),
 ('CL7','cdf2bcbef9d14c27b52c58b28a5ac229','Large language models','Pretraining, finetuning and in-context learning'),
]
source_records = []
for key,folder,title,detail in source_specs:
    row = conn.execute('select stored_path from documents where folder_id=? and original_name=?',(folder,'Slides.pdf')).fetchone()
    path = ROOT / 'library' / row[0]
    assert path.is_file(), path
    p(f'<b>{key}</b> <link href="{escape(path.as_uri())}" color="#156f7b">{escape(title)}</link> - {escape(detail)}.', 'Small2')
    source_records.append(dict(key=key,title=title,path=str(path),locator=detail))
h('Practical and supplementary reading')
p('Start with the code-along and practical notebooks on Toledo. The Scripting slides refer to <i>Python for Everybody</i> for fundamentals and regex, and NLTK book chapter 1 for text processing. Find sections by topic because chapter numbering can differ between editions. The course library catalog is SHARE_INDEX.md; the live library also has newer lectures than that catalog snapshot.', 'Small2')
p('Not present in the inspected local course files: standalone full Toledo project briefs, the provided project datasets, the exact Scripting deadline, the final exam AI policy, and a detailed CL marking rubric. Resolve these on Toledo before submission. No paid services or new dataset collection are needed to begin the preparation tasks.', 'Small2')

def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor('#d1e1e6'))
    canvas.line(18*mm, 16*mm, 192*mm, 16*mm)
    canvas.setFont('Helvetica',8)
    canvas.setFillColor(colors.HexColor('#52616b'))
    canvas.drawString(18*mm, 11*mm, '6 CREDIT PROJECT PREPARATION | 25 NOV 2026')
    canvas.drawRightString(192*mm,11*mm,str(doc.page))
    canvas.restoreState()

doc = SimpleDocTemplate(str(OUT), pagesize=(210*mm,297*mm), rightMargin=18*mm,leftMargin=18*mm,topMargin=17*mm,bottomMargin=22*mm,title='Six credit project preparation',author='Study preparation')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
(ROOT/'output/project-preparation/source-index.json').write_text(json.dumps(source_records,indent=2)+'\n')
print(OUT)
