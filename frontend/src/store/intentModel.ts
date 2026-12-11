// The phone's own small model for her voice home, so it understands her with no internet:
// multilingual MiniLM (a 12-layer BERT-like sentence model, 384 numbers per sentence, Hindi and
// Hinglish included), quantized to 8 bits. It is downloaded once when she asks (about 135 MB), each
// file checked against its SHA-256, and kept in the app's own cache; then it runs on the phone
// (ONNX Runtime in WebAssembly, one thread). It turns a sentence into a vector; flow/route compares
// it with the examples' vectors. It picks a screen only, never an amount (rule 2).
// Prototype: the files come from Hugging Face at a pinned revision. Before a pilot they move to our
// own server in India (rule 6).
import { fetchPublic } from '../api/client'
import { allExamples, type Example } from '../flow/route'

const REPO = 'https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/2c4055b12046f11709e9df2c122e59ffbdc2f900'
export const MODEL_FILES = [
  { name: 'tokenizer_config.json', bytes: 496, sha256: '3f5961b9ac86288cccdb97f32fb848d6187c78e1603958c53f3ea1f296b7d8a2' },
  { name: 'tokenizer.json', bytes: 17_082_913, sha256: 'b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441' },
  { name: 'onnx/model_quantized.onnx', bytes: 118_308_126, sha256: '66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc' },
] as const
export const MODEL_BYTES = MODEL_FILES.reduce((sum, f) => sum + f.bytes, 0)
const CACHE = 'lekhasakhi-intent-model-1'
const urlOf = (name: string) => `${REPO}/${name}`

export class ModelError extends Error {}

function cacheAvailable(): boolean {
  return typeof caches !== 'undefined' && typeof crypto !== 'undefined' && !!crypto.subtle
}

/** Are all the model's files kept on this phone? */
export async function modelKept(): Promise<boolean> {
  if (!cacheAvailable()) return false
  const cache = await caches.open(CACHE)
  const found = await Promise.all(MODEL_FILES.map((f) => cache.match(urlOf(f.name))))
  return found.every(Boolean)
}

async function sha256(data: ArrayBuffer): Promise<string> {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', data))
  return Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('')
}

/** Download the model once (she chose to), checking every file; `progress` gets 0..1. */
export async function downloadModel(progress: (fraction: number) => void): Promise<void> {
  if (!cacheAvailable()) throw new ModelError('Is phone par model rakhne ki jagah nahi hai.')
  void navigator.storage?.persist?.().catch(() => false)    // ask the phone not to clear it when space is short
  const cache = await caches.open(CACHE)
  let before = 0
  for (const file of MODEL_FILES) {
    const url = urlOf(file.name)
    if (await cache.match(url)) {
      before += file.bytes
      progress(before / MODEL_BYTES)
      continue
    }
    const blob = await fetchPublic(url, (got) => progress((before + got) / MODEL_BYTES))
    if (await sha256(await blob.arrayBuffer()) !== file.sha256) throw new ModelError('Model ki file theek se nahi aayi. Phir se download kijiye.')
    await cache.put(url, new Response(blob))
    before += file.bytes
  }
  progress(1)
}

/** Remove the model from this phone (to free the space). */
export async function forgetModel(): Promise<void> {
  unload()
  if (cacheAvailable()) await caches.delete(CACHE)
}

export interface IntentModel {
  /** Her sentence as a unit vector. */
  embed(text: string): Promise<Float32Array>
  /** The examples' vectors, made once when the model loads. */
  examples: Example[]
  /** How long the examples took, for the screen (ms). */
  warmMs: number
}

let loading: Promise<IntentModel> | null = null

export function unload(): void {
  loading = null
}

async function kept(cache: Cache, name: string): Promise<Response> {
  const res = await cache.match(urlOf(name))
  if (!res) throw new ModelError('Model is phone par nahi hai.')
  return res
}

async function open(): Promise<IntentModel> {
  if (!cacheAvailable()) throw new ModelError('Is phone par model nahi chal sakta.')
  const cache = await caches.open(CACHE)
  const [ort, { Tokenizer }] = await Promise.all([import('onnxruntime-web/wasm'), import('@huggingface/tokenizers')])
  ort.env.wasm.numThreads = 1          // the app's page is not cross-origin isolated: no shared memory
  const [config, vocabulary, weights] = await Promise.all([
    kept(cache, 'tokenizer_config.json').then((r) => r.json()),
    kept(cache, 'tokenizer.json').then((r) => r.json()),
    kept(cache, 'onnx/model_quantized.onnx').then((r) => r.arrayBuffer()),
  ])
  const tokenizer = new Tokenizer(vocabulary, config)
  const session = await ort.InferenceSession.create(new Uint8Array(weights), { executionProviders: ['wasm'] })

  async function embed(text: string): Promise<Float32Array> {
    const { ids, attention_mask: mask } = tokenizer.encode(text)
    const n = ids.length
    const tensor = (values: number[]) => new ort.Tensor('int64', BigInt64Array.from(values, BigInt), [1, n])
    const feeds: Record<string, InstanceType<typeof ort.Tensor>> = { input_ids: tensor(ids), attention_mask: tensor(mask) }
    if (session.inputNames.includes('token_type_ids')) feeds.token_type_ids = tensor(ids.map(() => 0))
    const out = (await session.run(feeds))[session.outputNames[0]]
    const data = out.data as Float32Array
    const size = out.dims[2]
    // The mean of the tokens' vectors (mean pooling, as the model was trained), made unit length.
    const v = new Float32Array(size)
    for (let i = 0; i < n; i++) for (let j = 0; j < size; j++) v[j] += data[i * size + j] / n
    const norm = Math.hypot(...v) || 1
    return v.map((x) => x / norm)
  }

  const started = performance.now()
  const examples: Example[] = []
  for (const e of allExamples()) examples.push({ place: e.place, vector: await embed(e.text) })
  return { embed, examples, warmMs: Math.round(performance.now() - started) }
}

/** The model, loaded once (a few seconds the first time); fails if it was never downloaded. */
export function loadModel(): Promise<IntentModel> {
  loading ??= open().catch((err: unknown) => {
    loading = null
    throw err
  })
  return loading
}

/** The model if it is already loaded or loading, else null: deciding never waits for a download. */
export function modelIfLoaded(): Promise<IntentModel> | null {
  return loading
}
