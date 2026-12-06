import { test, expect } from "@playwright/test";

test.use({ channel: "chrome", baseURL: "http://127.0.0.1:4187" });
test("phone onboarding, single-use pairing, private daily journal and disconnect", async ({
  page,
  request,
  browser,
}) => {
  const api = "http://127.0.0.1:18791/v1/family";
  const headers = { Authorization: "Bearer fixture-only" };
  expect(
    (await (await request.get(api + "/config")).json()).localEmulator,
  ).toBe(true);
  expect(
    await (await request.get(api + "/device", { headers })).json(),
  ).toEqual({});
  async function enter(tab, name, phone, direct = false, returning = false) {
    await tab.goto("http://127.0.0.1:4187");
    await expect(
      tab.getByRole("heading", { name: "Sign in to Sangi" }),
    ).toBeVisible();
    await expect(tab.getByRole("navigation")).toHaveCount(0);
    if (direct) {
      await tab.getByRole("link", { name: "Sign up" }).click();
      await tab.getByLabel("Your name").fill(name);
      await tab.getByLabel("Your family role").fill("Caregiver");
    }
    await tab.getByLabel("Mobile number").fill(phone.slice(3));
    await tab
      .getByRole("button", {
        name: direct ? "Sign up" : "Sign in",
        exact: true,
      })
      .click();
    if (!direct && !returning) {
      await expect(tab).toHaveURL(/#sign-up$/);
      await expect(tab.getByLabel("Mobile number")).toHaveValue(phone.slice(3));
      const inbox = await (
        await request.get(
          "http://127.0.0.1:19199/emulator/v1/projects/demo-sangi/verificationCodes",
        )
      ).json();
      expect(
        inbox.verificationCodes.filter((row) => row.phoneNumber === phone),
      ).toHaveLength(0);
      await tab.getByLabel("Your name").fill(name);
      await tab.getByLabel("Your family role").fill("Caregiver");
      await tab.getByRole("button", { name: "Sign up", exact: true }).click();
    }
    await expect(tab.locator("[name=otp]")).toBeVisible();
    const messages = await (
      await request.get(
        "http://127.0.0.1:19199/emulator/v1/projects/demo-sangi/verificationCodes",
      )
    ).json();
    const otp = messages.verificationCodes.findLast(
      (m) => m.phoneNumber === phone,
    ).code;
    await tab.locator("[name=otp]").fill(otp);
    await tab.getByRole("button", { name: "Verify and continue" }).click();
    await expect(
      tab.getByRole("heading", { name: "The family journal" }),
    ).toBeVisible();
  }
  const suffix = String(Date.now()).slice(-6);
  await enter(page, "Test caregiver", "+919551" + suffix);
  await page.getByText("Add family member", { exact: true }).click();
  await page.getByLabel("Family member’s name").fill("Test elder");
  await page.getByLabel("Relationship to you").fill("Mother");
  await page.getByRole("button", { name: "Create pairing code" }).click();
  await expect(page.getByAltText("Pairing QR code")).toBeVisible();
  const code = (await page.locator(".code").innerText()).replace(
    /[^A-Z2-9]/g,
    "",
  );
  const preview = await request.post(api + "/invitation", {
    headers,
    data: { code },
  });
  expect((await preview.json()).family).toBe("Test caregiver");
  const paired = await request.post(api + "/device", {
    headers,
    data: { code },
  });
  expect(paired.status()).toBe(200);
  const { member } = await paired.json();
  try {
    await expect(
      page.getByRole("heading", { name: "Family member connected" }),
    ).toBeVisible({ timeout: 15000 });
    await page.getByLabel("Close dialog").click();
    const event = {
      at: Math.floor(Date.now() / 1000),
      id: crypto.randomUUID(),
      kind: "message",
      member,
    };
    for (let attempt = 0; attempt < 2; attempt++)
      expect(
        (
          await request.post(api + "/activity", { headers, data: event })
        ).status(),
      ).toBe(200);
    await expect(page.getByText("Checked a shared message")).toHaveCount(1, {
      timeout: 15000,
    });
    const other = await browser.newPage();
    try {
      await enter(other, "Second caregiver", "+919552" + suffix, true);
      await expect(
        other.getByText("No activity shared for this day."),
      ).toBeVisible();
      await expect(other.getByText("Test elder")).toHaveCount(0);
    } finally {
      await other.close();
    }
    await page.reload();
    await expect(page.getByText("Checked a shared message")).toHaveCount(1);
    await page
      .getByRole("button", { name: "Test caregiver", exact: true })
      .click();
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Sign in to Sangi" }),
    ).toBeVisible();
    await enter(page, "Test caregiver", "+919551" + suffix, false, true);
    await expect(page.getByText("Checked a shared message")).toHaveCount(1);
    await page.getByRole("button", { name: "Previous day" }).click();
    await expect(
      page.getByText("No activity shared for this day."),
    ).toBeVisible();
  } finally {
    await request.delete(api + "/device", { headers });
  }
  expect(
    (await request.post(api + "/device", { headers, data: { code } })).status(),
  ).toBe(404);
  expect(
    (
      await request.post(api + "/activity", {
        headers,
        data: { member, kind: "call", id: crypto.randomUUID(), at: 1 },
      })
    ).status(),
  ).toBe(409);
});
test.setTimeout(90000);
