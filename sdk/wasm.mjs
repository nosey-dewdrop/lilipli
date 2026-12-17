// Accept bytes from fetch(), a local file or an embedded binary.
export async function createEngine(bytes) {
  const {instance} = await WebAssembly.instantiate(bytes)
  const {memory, lilipli_draft_json, lilipli_json_len} = instance.exports
  const decoder = new TextDecoder()
  return (cm, waist=0, fabric='soft', flare=82) => {
    if (![cm,waist].every(n=>Number.isInteger(n) && n>=0 && n<=90)
        || ![60,82,104].includes(flare) || !['soft','firm'].includes(fabric)) throw new RangeError('Invalid input')
    const ptr = lilipli_draft_json(cm,waist,Number(fabric==='firm'),flare)
    if (!ptr) throw new RangeError('Invalid measurements')
    return JSON.parse(decoder.decode(new Uint8Array(memory.buffer,ptr,lilipli_json_len())))
  }
}
