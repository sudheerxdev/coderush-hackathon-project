export const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

async function requestJson(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error || payload.message || 'Request failed');
  }

  return payload;
}

export async function loadDiseases() {
  const payload = await requestJson('/api/ml/diseases', { method: 'GET' });
  return payload.diseases || [];
}

export async function loadSymptoms(disease) {
  const payload = await requestJson(`/api/ml/symptoms/${encodeURIComponent(disease)}`, {
    method: 'GET',
  });
  return payload.symptoms || [];
}

export async function analyzeCase(formData) {
  const response = await fetch(`${API_BASE}/api/ai/case-intake`, {
    method: 'POST',
    body: formData,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || !payload.success) {
    throw new Error(payload.error || 'Case analysis failed');
  }
  return payload;
}

export async function predictDisease(payload) {
  return requestJson('/api/ml/predict', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function runTriage(payload) {
  return requestJson('/api/ai/triage', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function generateFollowupPlan(payload) {
  return requestJson('/api/ai/followup-plan', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}