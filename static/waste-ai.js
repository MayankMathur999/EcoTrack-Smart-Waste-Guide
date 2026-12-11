
const WASTE_LABELS = [
  "can",
  "glass",
  "organic",
  "other",
  "paper",
  "plastic_bottle",
  "plastic_other"
];

let wasteSession = null;

async function loadWasteModel() {
  if (wasteSession) return wasteSession;

  if (!window.ort) {
    throw new Error("ONNX Runtime did not load. Check your internet connection.");
  }

  wasteSession = await ort.InferenceSession.create(
    "/static/model/model.onnx",
    { executionProviders: ["wasm"] }
  );

  return wasteSession;
}

async function classifyWasteImage(file) {
  const session = await loadWasteModel();

  const bitmap = await createImageBitmap(file);

  // Center-crop image into a square.
  const size = Math.min(bitmap.width, bitmap.height);
  const sx = (bitmap.width - size) / 2;
  const sy = (bitmap.height - size) / 2;

  const canvas = document.createElement("canvas");
  canvas.width = 224;
  canvas.height = 224;

  const ctx = canvas.getContext("2d", {
    willReadFrequently: true
  });

  ctx.drawImage(
    bitmap,
    sx, sy, size, size,
    0, 0, 224, 224
  );

  bitmap.close();

  const pixels = ctx.getImageData(0, 0, 224, 224).data;
  const input = new Float32Array(224 * 224 * 3);

  // NHWC layout, RGB channels, normalized to [-1, 1].
  for (let i = 0; i < 224 * 224; i++) {
    input[i * 3] = pixels[i * 4] / 127.5 - 1;
    input[i * 3 + 1] = pixels[i * 4 + 1] / 127.5 - 1;
    input[i * 3 + 2] = pixels[i * 4 + 2] / 127.5 - 1;
  }

  const inputName = session.inputNames[0];

  const tensor = new ort.Tensor(
    "float32",
    input,
    [1, 224, 224, 3]
  );

  const results = await session.run({
    [inputName]: tensor
  });

  const scores = results[session.outputNames[0]].data;

  let bestIndex = 0;

  for (let i = 1; i < scores.length; i++) {
    if (scores[i] > scores[bestIndex]) {
      bestIndex = i;
    }
  }

  const confidence = Number(scores[bestIndex]);

  return {
    label: WASTE_LABELS[bestIndex],
    confidence,
    percentage: Math.round(confidence * 100),
    needsConfirmation: confidence < 0.65
  };
}

window.classifyWasteImage = classifyWasteImage;
