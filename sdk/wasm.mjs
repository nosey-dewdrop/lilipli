// Accept bytes from fetch(), a local file or an embedded binary.
export async function createEngine(bytes) {
  const {instance} = await WebAssembly.instantiate(bytes)
  const {memory, lilipli_skirt_json, lilipli_json_len} = instance.exports
  const decoder = new TextDecoder()
  return (cm, waist=0, fabric='soft') => {
    if (![cm,waist].every(n=>Number.isInteger(n) && n>=0 && n<=90)
        || !['soft','firm'].includes(fabric)) throw new RangeError('Invalid input')
    const ptr = lilipli_skirt_json(cm,waist,Number(fabric==='firm'))
    if (!ptr) throw new RangeError('Invalid measurements')
    return JSON.parse(decoder.decode(new Uint8Array(memory.buffer,ptr,lilipli_json_len())))
  }
}
