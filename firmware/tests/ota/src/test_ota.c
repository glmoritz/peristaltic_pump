#include <errno.h>
#include <string.h>

#include <zephyr/ztest.h>

#include "ota_manifest.h"

#define SHA "00112233445566778899aabbccddeeffFFEEDDCCBBAA99887766554433221100"

static struct ota_manifest m;

static int parse(const char *json)
{
	static char buf[1024];

	zassert_true(strlen(json) < sizeof(buf));
	strcpy(buf, json);
	return ota_manifest_parse(buf, strlen(buf), &m);
}

ZTEST(ota, test_manifest_good)
{
	zassert_ok(parse("{\"version\":\"0.3.1\",\"url\":\"http://ha:8123/local/p.bin\","
			 "\"sha256\":\"" SHA "\",\"summary\":\"Quieter\",\"size\":798020}"));
	zassert_str_equal(m.version, "0.3.1");
	zassert_str_equal(m.url, "http://ha:8123/local/p.bin");
	zassert_str_equal(m.summary, "Quieter");
	zassert_equal(m.sha256[0], 0x00);
	zassert_equal(m.sha256[1], 0x11);
	zassert_equal(m.sha256[16], 0xff);

	/* the summary is optional */
	zassert_ok(parse("{\"version\":\"0.3.2\",\"url\":\"http://h/p\",\"sha256\":\"" SHA "\"}"));
	zassert_str_equal(m.summary, "");
}

ZTEST(ota, test_manifest_bad)
{
	static char url[CONFIG_PUMP_OTA_URL_SIZE + 256];

	zassert_ok(parse("{\"version\":\"1.0.0\",\"url\":\"http://h/p\",\"sha256\":\"" SHA "\"}"));

	zassert_equal(parse(""), -EINVAL);
	zassert_equal(parse("garbage"), -EINVAL);
	zassert_equal(parse("{}"), -EINVAL);
	zassert_equal(parse("{\"version\":\"2.0.0\",\"url\":\"http://h/p\"}"), -EINVAL);
	zassert_equal(parse("{\"version\":\"v2\",\"url\":\"http://h/p\",\"sha256\":\"" SHA "\"}"),
		      -EINVAL);
	zassert_equal(parse("{\"version\":\"2.0.0\",\"url\":\"https://h/p\",\"sha256\":\"" SHA
			    "\"}"), -EINVAL, "TLS is not built in");
	zassert_equal(parse("{\"version\":\"2.0.0\",\"url\":\"http://h/p\",\"sha256\":\"abcd\"}"),
		      -EINVAL);
	zassert_equal(parse("{\"version\":\"2.0.0\",\"url\":\"http://h/p\",\"sha256\":\""
			    "zz112233445566778899aabbccddeeffffeeddccbbaa99887766554433221100\"}"),
		      -EINVAL);

	/* a URL that does not fit is refused, not cut */
	strcpy(url, "{\"version\":\"2.0.0\",\"url\":\"http://h/");
	memset(&url[strlen(url)], 'a', CONFIG_PUMP_OTA_URL_SIZE);
	strcat(url, "\",\"sha256\":\"" SHA "\"}");
	zassert_equal(parse(url), -EINVAL);

	zassert_str_equal(m.version, "1.0.0", "a bad manifest must not replace a good one");
}

ZTEST(ota, test_version_order)
{
	zassert_true(ota_version_newer("0.3.1", "0.3.0"));
	zassert_true(ota_version_newer("0.10.0", "0.9.9"));
	zassert_true(ota_version_newer("1.0.0", "0.99.99"));
	zassert_false(ota_version_newer("0.3.0", "0.3.0"));
	zassert_false(ota_version_newer("0.2.9", "0.3.0"));
	zassert_false(ota_version_newer("0.9.9", "1.0.0"));

	zassert_false(ota_version_newer("", "0.3.0"));
	zassert_false(ota_version_newer("1.0", "0.3.0"));
	zassert_false(ota_version_newer("1.0.0.1", "0.3.0"));
	zassert_false(ota_version_newer("1.0.0-rc1", "0.3.0"));
	zassert_false(ota_version_newer("-1.0.0", "0.3.0"));
	zassert_false(ota_version_newer(" 1.0.0", "0.3.0"));
	zassert_false(ota_version_newer("256.0.0", "0.3.0"));
}

ZTEST(ota, test_reboot_only_when_safe)
{
	const int64_t late = CONFIG_PUMP_OTA_LOW_WAIT_S;
	struct app_status st = {.state = CTL_FILL};

	zassert_true(ota_reboot_ok(&st, 0), "L dry: the lowest point");
	st.low_wet = true;
	zassert_false(ota_reboot_ok(&st, late - 1));
	zassert_true(ota_reboot_ok(&st, late), "waited long enough: H dry will do");
	st.high_wet = true;
	zassert_false(ota_reboot_ok(&st, late), "never above H");

	st = (struct app_status){.state = CTL_IDLE};
	zassert_true(ota_reboot_ok(&st, 0));
	st.manual = true;
	zassert_false(ota_reboot_ok(&st, late));
	st = (struct app_status){.state = CTL_FILL, .problem = true};
	zassert_false(ota_reboot_ok(&st, late));
	st = (struct app_status){.state = CTL_SENSOR_FAULT, .sensor_fault = true};
	zassert_false(ota_reboot_ok(&st, late));
	st = (struct app_status){.state = CTL_EMERGENCY};
	zassert_false(ota_reboot_ok(&st, late));
}

ZTEST_SUITE(ota, NULL, NULL, NULL, NULL, NULL);
