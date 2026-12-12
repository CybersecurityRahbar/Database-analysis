const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync(new URL("../app.js", `file://${__filename}`), "utf8");
const fakeWindow = {};
const fakeDocument = {
  addEventListener() {},
  getElementById(id) {
    if (id === "defaultCountry") return { value: "YE" };
    return { value: "" };
  }
};
vm.runInNewContext(source, { window: fakeWindow, document: fakeDocument, console, setTimeout, clearTimeout });
const engine = fakeWindow.DatabaseAnalyzerEngine;

test("extracts a labelled multi-line account without losing the numeric platform ID", () => {
  const [record] = engine.parseText([
    "Username: phantom_77",
    "Password: Demo@12345",
    "Phone: +967 771 234 567",
    "Platform: Telegram",
    "ID: 928371"
  ].join("\n"), "labelled.txt", "YE");

  assert.equal(record.username, "phantom_77");
  assert.equal(record.password, "Demo@12345");
  assert.equal(record.phone, "+967771234567");
  assert.equal(record.phone_country, "YE");
  assert.equal(record.platform, "Telegram");
  assert.equal(record.platform_id, "928371");
});

test("splits a mixed pipe-delimited row and infers platform from its profile URL", () => {
  const [record] = engine.parseText(
    "سارة أحمد | sara_90 | 8472910 | +966 55 123 4567 | https://instagram.com/sara_90",
    "mixed.txt",
    "YE"
  );

  assert.equal(record.display_name, "سارة أحمد");
  assert.equal(record.username, "sara_90");
  assert.equal(record.platform_id, "8472910");
  assert.equal(record.phone, "+966551234567");
  assert.equal(record.platform, "Instagram");
});

test("does not classify a short numeric ID as a phone number", () => {
  const [record] = engine.parseText("ID: 928371", "id.txt", "YE");
  assert.equal(record.platform_id, "928371");
  assert.equal(record.phone, "");
});

test("parses login and password pairs", () => {
  const [labelled] = engine.parseText("Login: ghost_user : TestPass88", "login.txt", "YE");
  const [plain] = engine.parseText("ghost_88:Pass1234", "pair.txt", "YE");

  assert.equal(labelled.username, "ghost_user");
  assert.equal(labelled.password, "TestPass88");
  assert.equal(plain.username, "ghost_88");
  assert.equal(plain.password, "Pass1234");
});

test("uses the selected region for local phone numbers", () => {
  const match = engine.detectPhone("771234567", "YE");
  assert.equal(match.country, "YE");
  assert.equal(match.value, "771234567");
  assert.ok(match.confidence < 0.7, "local length-only matches must remain low confidence");
});

test("maps named CSV columns to semantic fields instead of relying on cell positions", () => {
  const rows = [
    ["Name", "Username", "Phone", "ID", "Profile URL", "Password"],
    ["Sara Ahmed", "sara_90", "+966 55 123 4567", "8472910", "https://instagram.com/sara_90", "ExamplePass7"]
  ];
  const [record] = engine.parseRows(rows, "accounts.csv", "YE");

  assert.equal(record.display_name, "Sara Ahmed");
  assert.equal(record.username, "sara_90");
  assert.equal(record.phone, "+966551234567");
  assert.equal(record.platform_id, "8472910");
  assert.equal(record.profile_url, "https://instagram.com/sara_90");
  assert.equal(record.password, "ExamplePass7");
  assert.equal(record.source_line, 2);
});

test("converts Arabic-Indic digits before phone recognition", () => {
  const match = engine.detectPhone("+٩٦٧ ٧٧١ ٢٣٤ ٥٦٧", "YE");
  assert.equal(match.country, "YE");
  assert.equal(match.value, "+967771234567");
});

test("preserves unmatched columns as extra fields", () => {
  const [record] = engine.parseRows([
    ["Username", "Customer Note"],
    ["sample_user", "source note retained"]
  ], "extra.csv", "YE");
  assert.deepEqual(Array.from(record.extra_fields["Customer Note"]), ["source note retained"]);
});

test("round-trips structured JSON records with password and extra fields intact", () => {
  const [record] = engine.jsonToRecords({
    schemaVersion: 1,
    records: [{
      id: 77,
      username: "sample_user",
      password: "ExamplePass7",
      platform_id: "928371",
      raw_text: "sample_user | ExamplePass7 | 928371",
      extra_fields: { "note": ["retained"] },
      other_identifiers: ["alt-id"],
      confidence_avg: 92,
      review_status: "ready"
    }]
  }, "roundtrip.json", "YE");

  assert.equal(record.username, "sample_user");
  assert.equal(record.password, "ExamplePass7");
  assert.equal(record.platform_id, "928371");
  assert.equal(record.source_file, "roundtrip.json");
  assert.deepEqual(Array.from(record.extra_fields.note), ["retained"]);
  assert.deepEqual(Array.from(record.other_identifiers), ["alt-id"]);
  assert.equal(record.confidence_avg, 92);
});

test("learns repeated delimiter column roles across unlabelled TXT rows", () => {
  const text = [
    "Ahmed | ahmed_90 | 928371 | 771234567 | https://example.test/ahmed",
    "Sara | sara_90 | 839201 | 772345678 | https://example.test/sara",
    "Mona | mona_90 | 948271 | 773456789 | https://example.test/mona"
  ].join("\n");
  const records = engine.parseText(text, "repeated-pattern.txt", "YE");

  assert.equal(records.length, 3);
  assert.deepEqual(Array.from(records, record => record.platform_id), ["928371", "839201", "948271"]);
  assert.deepEqual(Array.from(records, record => record.phone), ["771234567", "772345678", "773456789"]);
  assert.equal(records[0].display_name, "Ahmed");
});

test("does not treat a random ten-digit number as a US phone based on its first digit", () => {
  assert.equal(engine.detectPhone("1234567890", "YE"), null);
});

test("recognizes a country calling code without plus only when national length fits", () => {
  const phone = engine.detectPhone("967771234567", "YE");
  assert.equal(phone.country, "YE");
  assert.equal(phone.value, "+967771234567");
});

test("profiles multiple file templates and flags shared identifiers without merging", () => {
  const labelled = engine.parseText(
    "Username: same_user\nPassword: DemoPass1\n\nUsername: other_user\nPassword: DemoPass2",
    "labelled.txt",
    "YE"
  );
  const delimited = engine.parseText(
    "Ahmed | same_user | 928371 | 771234567 | https://example.test/ahmed\nSara | sara_90 | 839201 | 772345678 | https://example.test/sara",
    "rows.txt",
    "YE"
  );
  const report = engine.inspectImportBatch([
    { file: "labelled.txt", count: labelled.length, records: labelled },
    { file: "rows.txt", count: delimited.length, records: delimited }
  ]);

  assert.equal(report.recordCount, 4);
  assert.ok(report.shapes.length >= 2, "the report should identify more than one record template");
  assert.ok(report.potentialDuplicateGroups.some(group => group.key === "username:same user"));
  assert.equal(labelled.length + delimited.length, report.recordCount);
});

test("profile worker reports mixed shapes and candidate matches", () => {
  const workerSource = fs.readFileSync(new URL("../profile-worker.js", `file://${__filename}`), "utf8");
  const messages = [];
  const workerSelf = { postMessage(message) { messages.push(message); } };
  vm.runInNewContext(workerSource, { self: workerSelf });

  workerSelf.onmessage({
    data: {
      files: [{ name: "sample.txt", count: 2, error: "" }],
      records: [
        { id: 1, username: "shared_user", password: "DemoPass1", source_file: "sample.txt", source_line: 1, confidence_avg: 92, review_status: "ready" },
        { id: 2, username: "shared_user", phone: "771234567", source_file: "sample.txt", source_line: 2, confidence_avg: 60, review_status: "review", raw_text: "shared_user | 771234567" }
      ]
    }
  });

  assert.equal(messages[0].ok, true);
  assert.equal(messages[0].report.recordCount, 2);
  assert.ok(messages[0].report.shapes.length >= 2);
  assert.ok(messages[0].report.potentialDuplicateGroups.some(group => group.key === "username:shared user"));
  assert.equal(messages[0].report.lowConfidence.length, 1);
});
