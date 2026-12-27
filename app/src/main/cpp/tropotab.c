// tropotab.c - what the Pi's programs get from other programs (c2enc and c2dec, ffmpeg's filters, Pillow's WebP) and
// the tablet hasn't got: Codec2 for the voice memos, WebP for the photos that go as data, and the filters that make a
// recording ready for the radio. A plain C library, called from Python through ctypes (python/tropotab/native.py).
//
// Codec2 is David Rowe's (codec2/, LGPL 2.1: only the parts of 1.2.0 that modes 1300 and 700C use, its code books made
// with its own generate_codebook). WebP is Google's libwebp (third_party/libwebp, BSD).

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "codec2.h"
#include "webp/decode.h"
#include "webp/encode.h"

#define API __attribute__((visibility("default")))

API int tt_version(void) { return 1; }

API void tt_free(void *p) { free(p); }

// --- Codec2: what c2enc and c2dec do with a file, whole frames only ---------------------------------------------------

static int c2_mode(int mode)
{
	return mode == 1300 ? CODEC2_MODE_1300 : mode == 700 ? CODEC2_MODE_700C : -1;
}

// samples (whole frames of 320, 8 kHz) to bits: how many bytes came, or -1
API int tt_c2_encode(int mode, const int16_t *pcm, int samples, uint8_t *out, int room)
{
	int m = c2_mode(mode), n = 0;
	struct CODEC2 *c = m < 0 ? NULL : codec2_create(m);
	if (!c) return -1;
	const int step = codec2_samples_per_frame(c), bytes = (codec2_bits_per_frame(c) + 7) / 8;
	int16_t *frame = malloc(sizeof(int16_t) * step);
	for (int at = 0; frame && at + step <= samples && n + bytes <= room; at += step, n += bytes) {
		memcpy(frame, pcm + at, sizeof(int16_t) * step);
		codec2_encode(c, out + n, frame);
	}
	if (!frame) n = -1;
	free(frame);
	codec2_destroy(c);
	return n;
}

// bits (whole frames) to samples: how many came, or -1
API int tt_c2_decode(int mode, const uint8_t *bits, int len, int16_t *out, int room)
{
	int m = c2_mode(mode), n = 0;
	struct CODEC2 *c = m < 0 ? NULL : codec2_create(m);
	if (!c) return -1;
	const int step = codec2_samples_per_frame(c), bytes = (codec2_bits_per_frame(c) + 7) / 8;
	for (int at = 0; at + bytes <= len && n + step <= room; at += bytes, n += step)
		codec2_decode(c, out + n, bits + at);
	codec2_destroy(c);
	return n;
}

// --- WebP -----------------------------------------------------------------------------------------------------------------

// 1 and its width, height and whether it has see-through parts; 0 when it isn't a WebP
API int tt_webp_info(const uint8_t *data, size_t n, int *w, int *h, int *alpha)
{
	WebPBitstreamFeatures f;
	if (WebPGetFeatures(data, n, &f) != VP8_STATUS_OK || f.has_animation) return 0;
	*w = f.width;
	*h = f.height;
	*alpha = f.has_alpha;
	return 1;
}

// Into rgb (3 bytes a pixel) or, with alpha, rgba (4): 1 when it worked
API int tt_webp_decode(const uint8_t *data, size_t n, int alpha, uint8_t *out, size_t room, int stride)
{
	return (alpha ? WebPDecodeRGBAInto(data, n, out, room, stride) : WebPDecodeRGBInto(data, n, out, room, stride)) != NULL;
}

// A photo of w x h (3 bytes a pixel, or 4 with alpha) as Pillow saves one: a lossy WebP (or a lossless one) at a quality
// (0 to 100) by a method (0 quick to 6 best). Its length, and where it is (tt_free it); 0 when it didn't work
API size_t tt_webp_encode(const uint8_t *px, int w, int h, int stride, int alpha, int lossless, float quality, int method,
	uint8_t **out)
{
	WebPConfig config;
	WebPPicture pic;
	WebPMemoryWriter mem;
	*out = NULL;
	if (!WebPConfigPreset(&config, WEBP_PRESET_DEFAULT, quality) || !WebPPictureInit(&pic)) return 0;
	config.lossless = lossless;
	config.method = method;
	if (!WebPValidateConfig(&config)) return 0;
	pic.use_argb = lossless;
	pic.width = w;
	pic.height = h;
	WebPMemoryWriterInit(&mem);
	pic.writer = WebPMemoryWrite;
	pic.custom_ptr = &mem;
	int ok = alpha ? WebPPictureImportRGBA(&pic, px, stride) : WebPPictureImportRGB(&pic, px, stride);
	ok = ok && WebPEncode(&config, &pic);
	WebPPictureFree(&pic);
	uint8_t *copy = ok ? malloc(mem.size) : NULL;	// free() for tt_free, whatever WebPFree is
	if (copy) memcpy(copy, mem.mem, mem.size);
	size_t n = copy ? mem.size : 0;
	WebPMemoryWriterClear(&mem);
	*out = copy;
	return n;
}

// --- Sound: ffmpeg's highpass, lowpass and acompressor (their defaults), and a change of rate --------------------------

typedef struct { double b0, b1, b2, a1, a2; } biquad;

static void run_biquad(float *x, int n, const biquad *q)
{
	double x1 = 0, x2 = 0, y1 = 0, y2 = 0;
	for (int i = 0; i < n; i++) {
		double in = x[i], y = q->b0 * in + q->b1 * x1 + q->b2 * x2 - q->a1 * y1 - q->a2 * y2;
		x2 = x1;
		x1 = in;
		y2 = y1;
		y1 = y;
		x[i] = (float)y;
	}
}

// The voice band: what is under hp Hz and over lp Hz off, 12 dB an octave (0: that side left alone)
API void tt_band(float *x, int n, double rate, double hp, double lp)
{
	for (int side = 0; side < 2; side++) {
		const double f = side ? lp : hp;
		if (f <= 0 || f >= rate / 2) continue;
		const double w = 2 * M_PI * f / rate, alpha = sin(w) / (2 * 0.707), c = cos(w), a0 = 1 + alpha;
		biquad q;
		q.b0 = q.b2 = (side ? 1 - c : 1 + c) / 2 / a0;
		q.b1 = (side ? 1 - c : -(1 + c)) / a0;
		q.a1 = -2 * c / a0;
		q.a2 = (1 - alpha) / a0;
		run_biquad(x, n, &q);
	}
}

static double hermite(double x, double x0, double x1, double p0, double p1, double m0, double m1)
{
	const double width = x1 - x0, t = (x - x0) / width;
	m0 *= width;
	m1 *= width;
	return ((2 * p0 + m0 - 2 * p1 + m1) * t + (-3 * p0 - 2 * m0 + 3 * p1 - m1)) * t * t + m0 * t + p0;
}

// Loud parts quieter by the ratio over the threshold (0 to 1), then all of it louder by makeup: as ffmpeg's acompressor
// works, by the power of the sound, with its soft knee
API void tt_compress(float *x, int n, double rate, double threshold, double ratio, double attack_ms, double release_ms,
	double makeup)
{
	const double knee = 2.82843, thres = log(threshold), k0 = log(threshold / sqrt(knee)), k1 = log(threshold * sqrt(knee));
	const double k1c = (k1 - thres) / ratio + thres, start = threshold * threshold / knee;
	const double attack = fmin(1, 1 / (attack_ms * rate / 4000)), release = fmin(1, 1 / (release_ms * rate / 4000));
	double level = 0;
	for (int i = 0; i < n; i++) {
		const double p = (double)x[i] * x[i];
		double gain = 1;
		level += (p - level) * (p > level ? attack : release);
		if (level > start) {
			const double s = 0.5 * log(level);
			const double to = s < k1 ? hermite(s, k0, k1, k0, k1c, 1, 1 / ratio) : (s - thres) / ratio + thres;
			gain = exp(to - s);
		}
		x[i] = (float)(x[i] * gain * makeup);
	}
}

// Another rate: each new sample from the old ones about it, weighted by a windowed sinc, so nothing over the lower
// rate's band folds back. How many samples came (room of them at most)
API int tt_resample(const float *in, int n, double from, float *out, int room, double to)
{
	const double cut = 0.47 * fmin(from, to) / from;	// of the old rate
	const int half = (int)ceil(16 / (2 * cut));		// 16 zero crossings each side
	int m = (int)floor(n * to / from);
	if (m > room) m = room;
	for (int i = 0; i < m; i++) {
		const double at = i * from / to;
		const int mid = (int)floor(at);
		double sum = 0, weight = 0;
		for (int k = mid - half + 1; k <= mid + half; k++) {
			const double d = k - at, u = d / half;
			if (u <= -1 || u >= 1) continue;
			const double w = (0.42 + 0.5 * cos(M_PI * u) + 0.08 * cos(2 * M_PI * u)) *
				(fabs(d) < 1e-9 ? 2 * cut : sin(2 * M_PI * cut * d) / (M_PI * d));
			weight += w;
			if (k >= 0 && k < n) sum += w * in[k];
		}
		out[i] = (float)(sum / weight);
	}
	return m;
}
