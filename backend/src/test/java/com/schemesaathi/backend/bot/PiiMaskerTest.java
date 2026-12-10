package com.schemesaathi.backend.bot;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class PiiMaskerTest {

	@ParameterizedTest(name = "{0}")
	@CsvSource(delimiter = '|', value = {
			"my aadhaar is 1234 5678 9012       | my aadhaar is [aadhaar]",
			"aadhaar 1234-5678-9012 hai         | aadhaar [aadhaar] hai",
			"aadhaar 123456789012               | aadhaar [aadhaar]",
			"call 9876543210 please             | call [phone] please",
			"call +91 98765 43210               | call [phone]",
			"मेरा नंबर 09876543210 है            | मेरा नंबर [phone] है",
	})
	void masksAadhaarAndPhoneNumbers(String input, String expected) {
		assertThat(PiiMasker.mask(input)).isEqualTo(expected);
	}

	@ParameterizedTest(name = "{0}")
	@CsvSource(delimiter = '|', value = {
			"PM Kisan gives Rs 6000 per year",
			"income below 2,50,000",
			"born 15-08-1990, age 34",
			"loan up to 1000000",             // 7 digits: an amount, not a phone
			"application id 1234567",
	})
	void leavesAmountsAndDatesAlone(String input) {
		assertThat(PiiMasker.mask(input)).isEqualTo(input);
	}
}
