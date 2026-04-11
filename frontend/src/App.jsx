import React, { useEffect, useMemo, useState } from 'react';
import { BrowserRouter, Navigate, NavLink, Route, Routes } from 'react-router-dom';
import { FaBolt, FaBrain, FaChevronRight, FaFlask, FaHeartbeat, FaLayerGroup, FaPlay, FaStethoscope, FaShieldAlt, FaUserMd } from 'react-icons/fa';
import { API_BASE, BACKEND_APP_URL, analyzeCase, generateFollowupPlan, loadDiseases, loadSymptoms, predictDisease, runTriage } from './lib/api';

const demoCases = {
  diabetes: {
    disease: 'Diabetes',
    age: 52,
    reportText: 'Age 52. Glucose 182 mg/dL. Frequent thirst, fatigue, blurred vision, and slow wound healing. Family history of diabetes.',
    imageType: 'eyes',
  },
  respiratory: {
    disease: 'Pneumonia',
    age: 41,
    reportText: 'Age 41. Fever 38.6 C, cough, shortness of breath, chest discomfort, and worsening fatigue over 3 days.',
    imageType: 'eyes',
  },
  skin: {
    disease: 'Melanoma',
    age: 37,
    reportText: 'Age 37. Irregular pigmented lesion with asymmetry, border changes, and recent growth noted on skin exam.',
    imageType: 'skin',
  },
};

const featureCards = [
  {
    icon: FaBrain,
    title: 'Explainable decision trail',
    text: 'Show why the result appeared with matched symptoms, extracted metrics, and ranked presets.',
  },
  {
    icon: FaShieldAlt,
    title: 'Smart triage guardrail',
    text: 'Surface emergency and urgent cases with clear next-step guidance before the user gets lost in a score.',
  },
  {
    icon: FaHeartbeat,
    title: 'AI follow-up automation',
    text: 'Generate a 3-day plan tailored to risk, symptoms, age, and image context.',
  },
];

const fallbackDiseases = [
  { key: 'diabetes', name: 'Diabetes' },
  { key: 'hypertension', name: 'Hypertension' },
  { key: 'covid19', name: 'Covid19' },
  { key: 'heart_disease', name: 'Heart Disease' },
  { key: 'influenza', name: 'Influenza' },
  { key: 'malaria', name: 'Malaria' },
  { key: 'diabetes_type_2', name: 'Diabetes Type 2' },
  { key: 'breast_cancer', name: 'Breast Cancer' },
  { key: 'lung_cancer', name: 'Lung Cancer' },
  { key: 'colorectal_cancer', name: 'Colorectal Cancer' },
  { key: 'prostate_cancer', name: 'Prostate Cancer' },
  { key: 'stroke', name: 'Stroke' },
  { key: 'pneumonia', name: 'Pneumonia' },
  { key: 'tuberculosis', name: 'Tuberculosis' },
  { key: 'hepatitis_b', name: 'Hepatitis B' },
  { key: 'hepatitis_c', name: 'Hepatitis C' },
  { key: 'hiv_aids', name: 'HIV AIDS' },
  { key: 'alzheimers_disease', name: 'Alzheimers Disease' },
  { key: 'parkinsons_disease', name: 'Parkinsons Disease' },
  { key: 'multiple_sclerosis', name: 'Multiple Sclerosis' },
  { key: 'epilepsy', name: 'Epilepsy' },
  { key: 'asthma', name: 'Asthma' },
];

function App() {
  return (
    <BrowserRouter>
      <Shell>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/case-studio" element={<CaseStudioPage />} />
          <Route path="/doctor-dashboard" element={<DoctorDashboardPage />} />
          <Route path="/patient-dashboard" element={<PatientDashboardPage />} />
          <Route path="/features" element={<FeaturesPage />} />
          <Route path="/roadmap" element={<RoadmapPage />} />
          <Route path="/contact" element={<ContactPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Shell>
    </BrowserRouter>
  );
}

function Shell({ children }) {
  const [darkMode, setDarkMode] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem('dpv2-theme');
    const initialDark = saved ? saved === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
    setDarkMode(initialDark);
  }, []);

  useEffect(() => {
    document.body.classList.toggle('dark-mode', darkMode);
    localStorage.setItem('dpv2-theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-mark">
          <span className="brand-mark__icon"><FaHeartbeat /></span>
          <div>
            <strong>Disease Predictor v2</strong>
            <p>Explainable multimodal triage</p>
          </div>
        </div>

        <nav className="nav-links">
          <NavLink to="/" end>Home</NavLink>
          <NavLink to="/case-studio">Case Studio</NavLink>
          <NavLink to="/doctor-dashboard">Doctor Dashboard</NavLink>
          <NavLink to="/patient-dashboard">Patient Dashboard</NavLink>
          <NavLink to="/features">Features</NavLink>
          <NavLink to="/roadmap">Roadmap</NavLink>
          <NavLink to="/contact">Contact</NavLink>
        </nav>

        <button className="theme-toggle" type="button" onClick={() => setDarkMode((value) => !value)}>
          {darkMode ? 'Light mode' : 'Dark mode'}
        </button>
      </header>

      <main className="page-wrap">{children}</main>

      <footer className="footer-bar">
        <span>Hackathon-ready frontend</span>
        <span>Flask backend · React UI · Netlify deployable</span>
      </footer>
    </div>
  );
}

function HomePage() {
  return (
    <div className="page-grid">
      <section className="hero-card hero-card--home">
        <div className="eyebrow"><FaFlask /> Hackathon demo · Bayesian + ML reasoning</div>
        <h1>Disease prediction that feels like a product, not a prototype.</h1>
        <p>
          Turn scattered symptoms, report text, and image signals into one explainable workflow with triage, follow-up,
          and judge-friendly evidence.
        </p>
        <div className="hero-actions">
          <NavLink className="primary-btn" to="/case-studio">
            Open case studio <FaChevronRight />
          </NavLink>
          <NavLink className="secondary-btn" to="/features">
            View wow features
          </NavLink>
        </div>

        <div className="metric-row">
          <Metric label="Models" value="ML + Bayesian" />
          <Metric label="Modes" value="Text + Image" />
          <Metric label="Output" value="PDF + AI guidance" />
        </div>
      </section>

      <aside className="glass-panel glass-panel--stacked">
        <Card title="Problem statement" icon={FaUserMd} accent>
          Fragmented health data makes early risk understanding slow and confusing.
        </Card>
        <Card title="What we solve" icon={FaLayerGroup}>
          One explainable flow for intake, prediction, triage, and follow-up.
        </Card>
        <Card title="Judge value" icon={FaBolt}>
          Clear story, polished UI, and a live demo that shows impact in under 2 minutes.
        </Card>
      </aside>

      <section className="wide-card">
        <SectionHeading kicker="Why it wins" title="Three things judges notice immediately" />
        <div className="feature-grid">
          {featureCards.map((feature) => (
            <FeatureCard key={feature.title} {...feature} />
          ))}
        </div>
      </section>
    </div>
  );
}

function CaseStudioPage() {
  const [diseases, setDiseases] = useState([]);
  const [loadingDiseases, setLoadingDiseases] = useState(true);
  const [disease, setDisease] = useState('');
  const [symptoms, setSymptoms] = useState([]);
  const [selectedSymptoms, setSelectedSymptoms] = useState([]);
  const [reportText, setReportText] = useState('');
  const [age, setAge] = useState('');
  const [height, setHeight] = useState(170);
  const [weight, setWeight] = useState(60);
  const [imageType, setImageType] = useState('eyes');
  const [reportFile, setReportFile] = useState(null);
  const [imageFile, setImageFile] = useState(null);
  const [caseResult, setCaseResult] = useState(null);
  const [predictionResult, setPredictionResult] = useState(null);
  const [triageResult, setTriageResult] = useState(null);
  const [followupResult, setFollowupResult] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    loadDiseases()
      .then((items) => {
        if (!active) return;
        setDiseases(items);
        const first = items[0]?.name || items[0]?.key || 'Diabetes';
        setDisease(first);
      })
      .catch(() => {
        if (active) {
          setDiseases(fallbackDiseases);
          setDisease('Diabetes');
        }
      })
      .finally(() => {
        if (active) setLoadingDiseases(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!disease) return;
    loadSymptoms(disease)
      .then((items) => {
        setSymptoms(items);
      })
      .catch(() => {
        setSymptoms([]);
      });
  }, [disease]);

  const caseSummary = useMemo(() => {
    if (!caseResult) return null;
    return {
      title: caseResult.summary?.risk_level || 'Routine',
      nextStep: caseResult.summary?.recommended_next_step || 'Continue monitoring and apply suggestions',
      topPreset: caseResult.top_hospital_preset,
      decisionTrail: caseResult.decision_trail || [],
    };
  }, [caseResult]);

  async function handleAnalyze() {
    const formData = new FormData();
    if (reportFile) formData.append('report', reportFile);
    if (imageFile) {
      formData.append('image', imageFile);
      formData.append('image_type', imageType);
    }
    if (reportText.trim()) formData.append('report_text', reportText.trim());

    setBusy(true);
    try {
      const result = await analyzeCase(formData);
      setCaseResult(result);
    } catch (error) {
      setCaseResult({ error: error.message });
    } finally {
      setBusy(false);
    }
  }

  async function applySuggestions() {
    if (!caseResult?.success) return;
    const suggestedDisease = caseResult.report_analysis?.suggested_disease || caseResult.suggestions?.suggested_disease;
    if (suggestedDisease) {
      setDisease(suggestedDisease);
    }
    const ageHint = caseResult.extracted_metrics?.age;
    if (ageHint) setAge(String(ageHint));
    const matched = caseResult.report_analysis?.matched_symptom_keys || caseResult.suggestions?.matched_symptom_keys || [];
    setSelectedSymptoms(matched);
    return matched;
  }

  async function handlePredict(symptomOverride = null) {
    const predictionSymptoms = symptomOverride || selectedSymptoms;
    const payload = {
      disease,
      symptoms: predictionSymptoms,
      age: age ? Number(age) : null,
      height_cm: Number(height),
      weight_kg: Number(weight),
    };
    setBusy(true);
    try {
      const result = await predictDisease(payload);
      setPredictionResult(result);
      const triage = await runTriage({
        symptoms: predictionSymptoms,
        posterior_probability: (result.bayesian_analysis?.posterior || 0) / 100,
      });
      setTriageResult(triage);
      const followup = await generateFollowupPlan({
        disease: result.disease,
        risk_level: result.risk_assessment?.level || 'Moderate',
        symptoms: selectedSymptoms,
        posterior_probability: (result.bayesian_analysis?.posterior || 0) / 100,
        age: age ? Number(age) : null,
        image_result: caseResult?.image_analysis || null,
        language: 'english',
      });
      setFollowupResult(followup);
    } catch (error) {
      setPredictionResult({ error: error.message });
    } finally {
      setBusy(false);
    }
  }

  function loadDemoCase(key) {
    const preset = demoCases[key];
    if (!preset) return;
    setDisease(preset.disease);
    setAge(String(preset.age));
    setReportText(preset.reportText);
    setImageType(preset.imageType);
    setReportFile(null);
    setImageFile(null);
    setCaseResult(null);
    setPredictionResult(null);
    setTriageResult(null);
    setFollowupResult(null);
  }

  async function startJudgeDemo() {
    loadDemoCase('diabetes');
    await new Promise((resolve) => setTimeout(resolve, 150));
    await handleAnalyze();
    await new Promise((resolve) => setTimeout(resolve, 150));
    const matched = await applySuggestions();
    await new Promise((resolve) => setTimeout(resolve, 150));
    await handlePredict(matched);
  }

  return (
    <div className="studio-grid">
      <section className="studio-panel">
        <SectionHeading kicker="Smart automation" title="AI report intake and triage" />

        <div className="inline-actions">
          <button className="mini-pill" type="button" onClick={() => loadDemoCase('diabetes')}>Diabetes intake</button>
          <button className="mini-pill" type="button" onClick={() => loadDemoCase('respiratory')}>Respiratory red-flag</button>
          <button className="mini-pill" type="button" onClick={() => loadDemoCase('skin')}>Skin lesion case</button>
          <button className="primary-btn primary-btn--wide" type="button" onClick={startJudgeDemo} disabled={busy}>
            <FaPlay /> Start judge demo
          </button>
        </div>

        <div className="form-grid">
          <Field label="Paste report text" full>
            <textarea value={reportText} onChange={(event) => setReportText(event.target.value)} rows={5} placeholder="Paste notes, discharge summary, or lab observations..." />
          </Field>
          <Field label="Upload report file">
            <input type="file" onChange={(event) => setReportFile(event.target.files?.[0] || null)} />
          </Field>
          <Field label="Upload clinical image">
            <input type="file" accept="image/*" onChange={(event) => setImageFile(event.target.files?.[0] || null)} />
          </Field>
          <Field label="Image model">
            <select value={imageType} onChange={(event) => setImageType(event.target.value)}>
              <option value="eyes">Eyes</option>
              <option value="skin">Skin</option>
            </select>
          </Field>
        </div>

        <div className="action-row">
          <button className="secondary-btn" type="button" onClick={handleAnalyze} disabled={busy}>
            Analyze report
          </button>
          <button className="secondary-btn" type="button" onClick={applySuggestions} disabled={!caseResult?.success || busy}>
            Apply suggestions
          </button>
          <button className="secondary-btn" type="button" onClick={handlePredict} disabled={!selectedSymptoms.length || busy}>
            Generate prediction
          </button>
        </div>

        <SummaryBanner payload={caseResult} />
      </section>

      <section className="studio-panel studio-panel--results">
        <SectionHeading kicker="Input layer" title="Build the clinical picture" />

        <Field label="Select disease">
          <select value={disease} onChange={(event) => {
            setDisease(event.target.value);
            setSelectedSymptoms([]);
          }} disabled={loadingDiseases}>
            {diseases.map((item) => (
              <option key={item.key || item.name} value={item.name || item.key}>
                {item.name || item.key}
              </option>
            ))}
          </select>
        </Field>

        <div className="dual-grid">
          <Field label="Age">
            <input type="number" value={age} min="1" max="120" onChange={(event) => setAge(event.target.value)} />
          </Field>
          <Field label={`Height: ${height} cm`}>
            <input type="range" value={height} min="50" max="280" onChange={(event) => setHeight(event.target.value)} />
          </Field>
          <Field label={`Weight: ${weight} kg`}>
            <input type="range" value={weight} min="2" max="170" onChange={(event) => setWeight(event.target.value)} />
          </Field>
          <Metric label="BMI snapshot" value={formatBmi(height, weight)} />
        </div>

        <div className="symptom-cloud">
          {symptoms.length ? symptoms.map((item) => (
            <label key={item.key} className={`symptom-chip ${selectedSymptoms.includes(item.key) ? 'is-active' : ''}`}>
              <input
                type="checkbox"
                checked={selectedSymptoms.includes(item.key)}
                onChange={() => {
                  setSelectedSymptoms((current) =>
                    current.includes(item.key) ? current.filter((value) => value !== item.key) : [...current, item.key],
                  );
                }}
              />
              <span>{item.name}</span>
            </label>
          )) : <p className="muted-text">Select a disease to load symptoms.</p>}
        </div>

        {busy && <div className="status-chip">Processing case...</div>}

        <div className="stacked-results">
          <ResultCard title="Prediction" icon={FaBrain} result={predictionResult} />
          <ResultCard title="Smart triage guardrail" icon={FaShieldAlt} result={triageResult} />
          <ResultCard title="3-day follow-up plan" icon={FaHeartbeat} result={followupResult} />
        </div>
      </section>

      {caseSummary && (
        <section className="wide-card">
          <SectionHeading kicker="Explainability" title="Case summary and decision trail" />
          <div className="case-summary">
            <div className="case-summary__chip">
              <span>Risk level</span>
              <strong>{caseSummary.title}</strong>
            </div>
            <div className="case-summary__chip">
              <span>Next step</span>
              <strong>{caseSummary.nextStep}</strong>
            </div>
            <div className="case-summary__chip">
              <span>Top preset</span>
              <strong>{caseSummary.topPreset ? `${caseSummary.topPreset.disease} (${caseSummary.topPreset.score.toFixed(1)})` : 'No preset yet'}</strong>
            </div>
            <div className="case-summary__chip">
              <span>Image</span>
              <strong>{caseResult?.image_analysis?.success ? `${caseResult.image_analysis.prediction} (${caseResult.image_analysis.confidence}%)` : 'No image result yet'}</strong>
            </div>
          </div>
          <ul className="trail-list">
            {caseSummary.decisionTrail.length ? caseSummary.decisionTrail.map((item) => <li key={item}>{item}</li>) : <li>No decision trail available yet.</li>}
          </ul>
        </section>
      )}
    </div>
  );
}

function FeaturesPage() {
  return (
    <div className="page-grid page-grid--single">
      <section className="hero-card">
        <SectionHeading kicker="Three WOW features" title="Built for a hackathon judge audience" />
        <div className="feature-grid">
          {featureCards.map((feature) => (
            <FeatureCard key={feature.title} {...feature} />
          ))}
        </div>
      </section>
    </div>
  );
}

function RoadmapPage() {
  return (
    <div className="page-grid page-grid--single">
      <section className="hero-card">
        <SectionHeading kicker="Roadmap" title="How this scales beyond the demo" />
        <div className="roadmap-grid">
          <Card title="Product scale" icon={FaLayerGroup}>
            Add more disease packs, multilingual outputs, and hospital preset datasets for broader coverage.
          </Card>
          <Card title="Technical scale" icon={FaFlask}>
            Move heavy inference behind async jobs, cache ranked presets, and serve models from dedicated APIs.
          </Card>
          <Card title="Delivery scale" icon={FaBolt}>
            Pair the React frontend with the Flask API on Netlify + Render for a clean deployment story.
          </Card>
        </div>
      </section>
    </div>
  );
}

function ContactPage() {
  return (
    <div className="page-grid page-grid--single">
      <section className="hero-card">
        <SectionHeading kicker="Contact" title="Keep the demo and feedback loop simple" />
        <div className="contact-grid">
          <Card title="Project owner" icon={FaUserMd} accent>
            sudheerxdev and teammates can present this as a polished explainable AI workflow.
          </Card>
          <Card title="Submission tip" icon={FaStethoscope}>
            Add a 30 to 60 second video and a screenshot of the case-studio page to maximize judge recall.
          </Card>
        </div>
      </section>
    </div>
  );
}

function DoctorDashboardPage() {
  const [dashboard, setDashboard] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/doctor/dashboard`)
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(payload.message || payload.error || 'Failed to load doctor dashboard');
        }
        return payload;
      })
      .then((payload) => {
        if (!active) return;
        setDashboard(payload.data || null);
      })
      .catch((fetchError) => {
        if (active) setError(fetchError.message);
      });

    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="page-grid page-grid--single">
      <section className="hero-card">
        <SectionHeading kicker="Doctor dashboard" title="Clinical overview for reviewers and clinicians" />
        <div className="hero-actions">
          <a className="primary-btn" href={`${BACKEND_APP_URL}/doctor-dashboard`} target="_blank" rel="noreferrer">
            Open Render dashboard <FaChevronRight />
          </a>
          <a className="secondary-btn" href={`${BACKEND_APP_URL}/api/doctor/dashboard`} target="_blank" rel="noreferrer">
            View dashboard JSON
          </a>
        </div>

        {error ? <div className="banner banner--error">{error}</div> : null}

        {dashboard ? (
          <div className="metric-row">
            <Metric label="Patients" value={dashboard.total_patients ?? 0} />
            <Metric label="New cases" value={dashboard.new_cases ?? 0} />
            <Metric label="High risk" value={dashboard.high_risk_count ?? 0} />
            <Metric label="Critical" value={dashboard.critical_risk_count ?? 0} />
          </div>
        ) : (
          <p className="muted-text">Loading live doctor dashboard data from the backend.</p>
        )}

        {dashboard?.risk_distribution ? (
          <div className="roadmap-grid">
            {Object.entries(dashboard.risk_distribution).map(([level, item]) => (
              <Card key={level} title={level.toUpperCase()} icon={FaHeartbeat}>
                {item.count} cases · {item.percentage}%
              </Card>
            ))}
          </div>
        ) : null}
      </section>
    </div>
  );
}

function PatientDashboardPage() {
  return (
    <div className="page-grid page-grid--single">
      <section className="hero-card">
        <SectionHeading kicker="Patient dashboard" title="Personal health tracking and history" />
        <div className="hero-actions">
          <a className="primary-btn" href={`${BACKEND_APP_URL}/patient-dashboard`} target="_blank" rel="noreferrer">
            Open backend patient dashboard <FaChevronRight />
          </a>
          <a className="secondary-btn" href={`${BACKEND_APP_URL}/login?tab=signin`} target="_blank" rel="noreferrer">
            Sign in on Render
          </a>
        </div>

        <div className="roadmap-grid">
          <Card title="What appears here" icon={FaUserMd} accent>
            Prediction history, risk breakdown, and the most recent disease summaries for the logged-in patient.
          </Card>
          <Card title="Why it opens externally" icon={FaStethoscope}>
            The backend dashboard uses Flask session login, so the live version is served from Render.
          </Card>
        </div>
      </section>
    </div>
  );
}

function SummaryBanner({ payload }) {
  if (!payload) return null;
  if (payload.error) {
    return <div className="banner banner--error">{payload.error}</div>;
  }

  const topPreset = payload.top_hospital_preset;
  const summary = payload.summary?.recommended_next_step || 'Continue monitoring and apply suggestions';

  return (
    <div className="banner banner--success">
      <strong>Case analysis complete.</strong>
      <p>{summary}</p>
      <div className="banner__grid">
        <span>Suggested disease: <strong>{payload.report_analysis?.suggested_disease || 'No disease detected'}</strong></span>
        <span>Top preset: <strong>{topPreset ? topPreset.disease : 'N/A'}</strong></span>
        <span>Risk: <strong>{payload.summary?.risk_level || 'Routine'}</strong></span>
      </div>
    </div>
  );
}

function FeatureCard({ icon: Icon, title, text }) {
  return (
    <article className="feature-card">
      <span className="feature-card__icon"><Icon /></span>
      <h3>{title}</h3>
      <p>{text}</p>
    </article>
  );
}

function Card({ title, icon: Icon, children, accent = false }) {
  return (
    <article className={`info-card ${accent ? 'info-card--accent' : ''}`}>
      <div className="info-card__head">
        <span className="info-card__icon"><Icon /></span>
        <h3>{title}</h3>
      </div>
      <p>{children}</p>
    </article>
  );
}

function ResultCard({ title, icon: Icon, result }) {
  const level = result?.risk_level || result?.level_text || result?.level || result?.title;
  const summary = result?.plan_summary || result?.summary || result?.message || result?.description || 'No result yet';
  const details = result?.next_steps || result?.alerts || result?.tasks || result?.decision_trail || [];

  return (
    <article className="result-card">
      <div className="result-card__head">
        <span className="result-card__icon"><Icon /></span>
        <div>
          <h3>{title}</h3>
          {level && <p className="result-card__level">{level}</p>}
        </div>
      </div>
      <p className="result-card__summary">{summary}</p>
      {Array.isArray(details) && details.length > 0 && (
        <ul className="result-card__list">
          {details.map((item) => (
            <li key={typeof item === 'string' ? item : item.title || item.day}>
              {typeof item === 'string' ? item : item.details || item.message || item.title}
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}

function SectionHeading({ kicker, title }) {
  return (
    <div className="section-heading">
      <span>{kicker}</span>
      <h2>{title}</h2>
    </div>
  );
}

function Metric({ label, value }) {
  return (
    <div className="metric-card">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function Field({ label, children, full = false }) {
  return (
    <label className={`field ${full ? 'field--full' : ''}`}>
      <span>{label}</span>
      {children}
    </label>
  );
}

function formatBmi(height, weight) {
  const heightMeters = Number(height) / 100;
  const weightValue = Number(weight);
  if (!heightMeters || !weightValue) return '—';
  const bmi = weightValue / (heightMeters * heightMeters);
  return `${bmi.toFixed(1)}`;
}

export default App;