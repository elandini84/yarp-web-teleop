const OUTPUT_RATE = 16000;

/** Converts the microphone to 16 bit samples at 16 kHz, in blocks of a fixed length. */
class DownsamplingProcessor extends AudioWorkletProcessor {
    constructor(options) {
        super();
        this.length = options.processorOptions.bufferLength;
        this.ratio = sampleRate / OUTPUT_RATE;
        this.output = new Int16Array(this.length);
        this.filled = 0;
        this.sum = 0;
        this.count = 0;
        this.position = 0;
    }

    process(inputs) {
        const input = inputs[0][0];
        if (input) {
            for (const sample of input) {
                // Each output sample is the mean of the input samples it replaces
                this.sum += sample;
                this.count++;
                this.position++;
                if (this.position >= this.ratio) {
                    this.position -= this.ratio;
                    this.push(this.sum / this.count);
                    this.sum = 0;
                    this.count = 0;
                }
            }
        }
        return true;
    }

    push(value) {
        this.output[this.filled++] = Math.max(-1, Math.min(1, value)) * 32767;
        if (this.filled === this.length) {
            this.port.postMessage(this.output.buffer, [this.output.buffer]);
            this.output = new Int16Array(this.length);
            this.filled = 0;
        }
    }
}

registerProcessor("downsampling-processor", DownsamplingProcessor);
