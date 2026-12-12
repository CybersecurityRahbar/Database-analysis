/* Import profiling worker: computes a preview report off the UI thread. */
"use strict";

function normalize(value) {
  return String(value ?? "")
    .normalize("NFKD")
    .replace(/[\u064B-\u065F\u0670]/g, "")
    .replace(/[أإآ]/g, "ا")
    .replace(/ى/g, "ي")
    .toLowerCase()
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function recordShape(record) {
  const fields = [
    "display_name", "account_name", "username", "platform", "platform_id",
    "phone", "email", "password", "url", "profile_url"
  ];
  const present = fields.filter(field => Boolean(record[field]));
  const extra = Object.keys(record.extra_fields || {}).sort();
  const labels = {
    display_name: "اسم", account_name: "حساب", username: "مستخدم", platform: "منصة",
    platform_id: "معرف", phone: "هاتف", email: "بريد",
    password: "كلمة مرور", url: "رابط", profile_url: "رابط ملف"
  };
  return {
    key: present.join("+") + (extra.length ? "+extra:" + extra.join(",") : ""),
    label: present.map(field => labels[field]).join(" · ") +
      (extra.length ? " · حقول إضافية" : "") || "غير مصنف",
    fields: present,
    extra
  };
}

function identityTokens(record) {
  const tokens = [];
  for (const kind of ["email", "phone", "platform_id", "username"]) {
    const value = normalize(record[kind] || "");
    if (value.length >= 4) tokens.push({ kind, value });
  }
  return tokens;
}

function profile(payload) {
  const records = payload.records || [];
  const fieldNames = [
    "display_name", "account_name", "username", "platform", "platform_id",
    "phone", "email", "password", "url", "profile_url"
  ];
  const fieldCounts = {};
  for (const field of fieldNames) fieldCounts[field] = 0;

  const shapes = new Map();
  const identities = new Map();

  for (const record of records) {
    for (const field of fieldNames) if (record[field]) fieldCounts[field]++;

    const shape = recordShape(record);
    if (!shapes.has(shape.key)) {
      shapes.set(shape.key, { ...shape, count: 0, files: new Set() });
    }
    const current = shapes.get(shape.key);
    current.count++;
    if (record.source_file) current.files.add(record.source_file);

    for (const token of identityTokens(record)) {
      const key = token.kind + ":" + token.value;
      if (!identities.has(key)) identities.set(key, []);
      identities.get(key).push({
        id: record.id,
        source_file: record.source_file,
        source_line: record.source_line,
        [token.kind]: record[token.kind]
      });
    }
  }

  const potentialDuplicateGroups = [...identities.entries()]
    .filter(([, items]) => new Set(items.map(item => item.id)).size > 1)
    .map(([key, items]) => ({ key, items }));

  return {
    files: payload.files || [],
    recordCount: records.length,
    fieldCounts,
    shapes: [...shapes.values()]
      .map(shape => ({ ...shape, files: [...shape.files] }))
      .sort((a, b) => b.count - a.count),
    potentialDuplicateGroups,
    lowConfidence: records.filter(record => record.confidence_avg < 75).slice(0, 8),
    needsReview: records.filter(record => record.review_status !== "ready").length
  };
}

self.onmessage = event => {
  try {
    self.postMessage({ ok: true, report: profile(event.data || {}) });
  } catch (error) {
    self.postMessage({ ok: false, error: error?.message || String(error) });
  }
};
