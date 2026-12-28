/*
 * loke.c - a tablet in Download Mode, for the real Heimdall: put in the place of libusb (LD_PRELOAD), with a pretend "Loke",
 * Samsung's bootloader, at the other end of the cable. What it answers is what Heimdall's own source says that Loke does; more
 * than that isn't known here. What it is and what it was told is kept in the folder $LOKE:
 *
 *   there    it is plugged in, in Download Mode            pit      the table of its storage, that it gives when asked
 *   shaken   the greeting is done: it does that once       nosy     somebody else has talked to it, and it says nothing more
 *   parts    after so many pieces of a file it is gone     heard    what it was told, a line for each
 *   got-N    what was written to the part of its storage with the number N
 *
 *     gcc -shared -fPIC -o loke.so tests/loke.c
 */

#define _GNU_SOURCE
#include <libusb-1.0/libusb.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

struct libusb_device { int n; };
struct libusb_device_handle { int n; };

static struct libusb_device tablet;
static struct libusb_device_handle hold;
static libusb_device *list[2] = { &tablet, NULL };

static struct { unsigned char d[512]; int n; } say[64];         /* what it has to say, in turn */
static int first, last;
static unsigned char *file;                                     /* the pieces of a file since the last "that was all of it" */
static size_t had;
static uint32_t piece = 131072, wants, came;
static unsigned char pit[65536];
static size_t pit_size;

static const char *at(const char *name)
{
	static char p[600];
	snprintf(p, sizeof p, "%s/%s", getenv("LOKE"), name);
	return p;
}

static int is(const char *name) { return access(at(name), F_OK) == 0; }

static void mark(const char *name, int there)
{
	FILE *f;
	if (!there)
		remove(at(name));
	else if ((f = fopen(at(name), "w")))
		fclose(f);
}

static void heard(const char *what, ...)
{
	va_list v;
	FILE *f = fopen(at("heard"), "a");
	va_start(v, what);
	vfprintf(f, what, v);
	va_end(v);
	fputc('\n', f);
	fclose(f);
}

static void tell(const void *d, int n)
{
	memcpy(say[last % 64].d, d, n);
	say[last++ % 64].n = n;
}

static void answer(uint32_t type, uint32_t value)
{
	uint32_t a[2] = { type, value };
	tell(a, 8);
}

/* It goes off the USB, in the middle of things */
static int gone(void)
{
	int n = -1;
	FILE *f = fopen(at("parts"), "r");
	if (f) {
		if (fscanf(f, "%d", &n) != 1)
			n = -1;
		fclose(f);
		if (n > 0 && (f = fopen(at("parts"), "w"))) {
			fprintf(f, "%d", n - 1);
			fclose(f);
		}
	}
	if (n == 0) {
		heard("gone");
		mark("parts", 0);
		mark("there", 0);
		mark("shaken", 0);
	}
	return n == 0;
}

static void store(uint32_t id, const unsigned char *d, size_t n)
{
	char name[32];
	FILE *f;
	snprintf(name, sizeof name, "got-%u", id);
	f = fopen(at(name), "ab");
	fwrite(d, 1, n, f);
	fclose(f);
}

static int take(const unsigned char *d, int n)
{
	uint32_t a[8];
	if (n == 0)
		return 0;
	if (is("nosy"))
		return 0;                       /* (it hears, and says nothing) */
	if (n == 4 && !memcmp(d, "ODIN", 4)) {
		if (!is("shaken")) {
			mark("shaken", 1);
			heard("greeting");
			tell("LOKE", 4);
		}
		return 0;
	}
	if (!is("shaken"))
		return 0;
	if (wants) {
		if (gone())
			return LIBUSB_ERROR_NO_DEVICE;
		if ((uint32_t)n != piece) {
			heard("a piece of %d bytes, where %u were agreed", n, piece);
			return 0;
		}
		file = realloc(file, had + n);
		memcpy(file + had, d, n);
		had += n;
		wants--;
		answer(0, came++);
		return 0;
	}
	if (n != 1024) {
		heard("%d bytes that nobody asked for", n);
		return 0;
	}
	memcpy(a, d, sizeof a);
	switch (a[0] << 8 | a[1]) {
	case 0x6400:
		heard("begin %u", a[2]);
		piece = 131072;
		answer(0x64, a[2] ? 0x20000 : 0);
		break;
	case 0x6402:
		heard("total %llu", (unsigned long long)a[3] << 32 | a[2]);
		answer(0x64, 0);
		break;
	case 0x6405:
		piece = a[2];
		answer(0x64, 0);
		break;
	case 0x6501: {
		FILE *f = fopen(at("pit"), "rb");
		pit_size = f ? fread(pit, 1, sizeof pit, f) : 0;
		if (f)
			fclose(f);
		answer(0x65, pit_size);
		break;
	}
	case 0x6502: {
		size_t from = (size_t)a[2] * 500;
		if (from < pit_size)
			tell(pit + from, pit_size - from < 500 ? pit_size - from : 500);
		break;
	}
	case 0x6503:
		heard("table");
		answer(0x65, 0);
		break;
	case 0x6600:
		heard("write");
		had = 0;
		answer(0x66, 0);
		break;
	case 0x6602:
		wants = a[2] / piece;
		came = 0;
		had = 0;
		answer(0x66, 0);
		break;
	case 0x6603:
		if (a[2] || a[4] || a[3] > had) {
			heard("nonsense at the end of a file: %u %u %u", a[2], a[3], a[4]);
			answer(0xffffffff, 1);
			break;
		}
		store(a[6], file, a[3]);
		heard("part %u of kind %u: %u bytes%s", a[6], a[5], a[3], a[7] ? ", the last" : "");
		answer(0x66, 0);
		break;
	case 0x6700:
		heard("end");
		answer(0x67, 0);
		break;
	case 0x6701:
		heard("restart");
		answer(0x67, 0);
		mark("there", 0);
		mark("shaken", 0);
		break;
	default:
		heard("what? %x %x", a[0], a[1]);
	}
	return 0;
}

/* --- libusb, as much of it as Heimdall uses -------------------------------------------------------------------------------- */

static const struct libusb_endpoint_descriptor ends[2] = {
	{ .bLength = 7, .bDescriptorType = 5, .bEndpointAddress = 0x81, .bmAttributes = 2, .wMaxPacketSize = 512 },
	{ .bLength = 7, .bDescriptorType = 5, .bEndpointAddress = 0x01, .bmAttributes = 2, .wMaxPacketSize = 512 } };
static const struct libusb_endpoint_descriptor bell = {
	.bLength = 7, .bDescriptorType = 5, .bEndpointAddress = 0x82, .bmAttributes = 3, .wMaxPacketSize = 16, .bInterval = 9 };
static const struct libusb_interface_descriptor alts[2] = {
	{ .bLength = 9, .bDescriptorType = 4, .bInterfaceNumber = 0, .bNumEndpoints = 1, .bInterfaceClass = 2, .bInterfaceSubClass = 2, .endpoint = &bell },
	{ .bLength = 9, .bDescriptorType = 4, .bInterfaceNumber = 1, .bNumEndpoints = 2, .bInterfaceClass = 10, .endpoint = ends } };
static const struct libusb_interface faces[2] = { { &alts[0], 1 }, { &alts[1], 1 } };
static struct libusb_config_descriptor config = { .bLength = 9, .bDescriptorType = 2, .bNumInterfaces = 2, .bConfigurationValue = 1, .interface = faces };

int usleep(useconds_t us) { (void)us; return 0; }              /* (nobody has to read what it says while it waits) */

#ifdef libusb_init
#undef libusb_init
#endif
int libusb_init(libusb_context **c) { if (c) *c = (libusb_context *)&hold; return 0; }
int libusb_init_context(libusb_context **c, const struct libusb_init_option *o, int n) { (void)o; (void)n; return libusb_init(c); }
void libusb_exit(libusb_context *c) { (void)c; }
void libusb_set_debug(libusb_context *c, int level) { (void)c; (void)level; }
int libusb_set_option(libusb_context *c, enum libusb_option o, ...) { (void)c; (void)o; return 0; }

ssize_t libusb_get_device_list(libusb_context *c, libusb_device ***l)
{
	static libusb_device *none[1] = { NULL };
	(void)c;
	*l = is("there") ? list : none;
	return is("there") ? 1 : 0;
}

void libusb_free_device_list(libusb_device **l, int unref) { (void)l; (void)unref; }
libusb_device *libusb_ref_device(libusb_device *d) { return d; }
void libusb_unref_device(libusb_device *d) { (void)d; }

int libusb_get_device_descriptor(libusb_device *d, struct libusb_device_descriptor *i)
{
	(void)d;
	memset(i, 0, sizeof *i);
	i->bLength = 18;
	i->bDescriptorType = 1;
	i->idVendor = 0x04e8;
	i->idProduct = 0x685d;
	i->bNumConfigurations = 1;
	return 0;
}

int libusb_get_config_descriptor(libusb_device *d, uint8_t n, struct libusb_config_descriptor **c) { (void)d; (void)n; *c = &config; return 0; }
void libusb_free_config_descriptor(struct libusb_config_descriptor *c) { (void)c; }
int libusb_get_string_descriptor_ascii(libusb_device_handle *h, uint8_t i, unsigned char *d, int n) { (void)h; (void)i; (void)d; (void)n; return LIBUSB_ERROR_NOT_FOUND; }
int libusb_open(libusb_device *d, libusb_device_handle **h) { (void)d; *h = &hold; return 0; }
void libusb_close(libusb_device_handle *h) { (void)h; }

/* The kernel's own driver has it first, as a serial port: which has to let go of it */
static int serial = 1;
int libusb_claim_interface(libusb_device_handle *h, int i) { (void)h; (void)i; return serial ? LIBUSB_ERROR_BUSY : 0; }
int libusb_release_interface(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int libusb_detach_kernel_driver(libusb_device_handle *h, int i) { (void)h; (void)i; serial = 0; return 0; }
int libusb_attach_kernel_driver(libusb_device_handle *h, int i) { (void)h; (void)i; serial = 1; return 0; }
int libusb_set_auto_detach_kernel_driver(libusb_device_handle *h, int on) { (void)h; serial = !on; return 0; }
int libusb_set_interface_alt_setting(libusb_device_handle *h, int i, int a) { (void)h; (void)i; (void)a; return 0; }

int libusb_reset_device(libusb_device_handle *h)
{
	(void)h;
	heard("the USB anew");
	mark("shaken", 0);
	mark("nosy", 0);
	first = last;
	return 0;
}

int libusb_bulk_transfer(libusb_device_handle *h, unsigned char end, unsigned char *d, int n, int *did, unsigned int ms)
{
	(void)h; (void)ms;
	*did = 0;
	if (!is("there") && first == last)
		return LIBUSB_ERROR_NO_DEVICE;
	if (end & 0x80) {
		if (first == last)
			return LIBUSB_ERROR_TIMEOUT;
		*did = say[first % 64].n < n ? say[first % 64].n : n;
		memcpy(d, say[first++ % 64].d, *did);
		return 0;
	}
	*did = n;
	return take(d, n);
}
