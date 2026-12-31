const { test, expect } = require('@playwright/test');

const DEMO = { email: 'externo@datatest.com', password: 'password123' };
// Unique on each run, so the tests can be repeated on the same database
const RUN = Date.now();
const NIT = `900.${RUN}-1`;
const CODE = `E2E-${RUN}`;

async function logIn(page, { email, password }) {
  await page.goto('/login');
  await page.fill('#correo', email);
  await page.fill('#password', password);
  await page.click('button[type=submit]');
}

test('asks to log in before showing the inventory', async ({ page }) => {
  await page.goto('/productos');
  await expect(page).toHaveURL('/login');
});

test('rejects a wrong password', async ({ page }) => {
  await logIn(page, { ...DEMO, password: 'incorrecta' });
  await expect(page.locator('.alert-danger')).toHaveText('Credenciales inválidas');
  await expect(page).toHaveURL('/login');
});

test('the demo account can browse but not edit', async ({ page }) => {
  await logIn(page, DEMO);
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  await page.goto('/productos');
  await expect(page.getByRole('heading', { name: 'Productos' })).toBeVisible();
  await expect(page.getByText('Cargando listado...')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Registrar Producto' })).toHaveCount(0);
  await expect(page.getByTitle('Editar')).toHaveCount(0);

  // A failure says what happened and how to find it in the logs
  const failure = { code: 'unexpected_error', request_id: 'abc-123', cause: 'OperationalError: x' };
  await page.route('**/api/summary/', (route) =>
    route.fulfill({ status: 500, json: { detail: 'Error inesperado en Django.', ...failure } })
  );
  await page.goto('/');
  for (const text of ['Error inesperado en Django.', failure.cause, 'Referencia: abc-123']) {
    await expect(page.locator('.alert-danger')).toContainText(text);
  }
  await page.route('**/api/summary/', (route) => route.abort());
  await page.reload();
  await expect(page.locator('.alert-danger')).toContainText('No se pudo conectar con Django.');
});

test('opening the app wakes FastAPI only once', async ({ page }) => {
  let calls = 0;
  page.on('request', (request) => {
    if (request.url().endsWith(':8001/')) calls += 1;
  });
  await logIn(page, DEMO);
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  await page.locator('.nav-links').getByRole('link', { name: 'Productos' }).click();
  await expect(page.getByRole('heading', { name: 'Productos', exact: true })).toBeVisible();
  expect(calls).toBe(1);
});

test('going back to a page does not load its data again', async ({ page }) => {
  await logIn(page, DEMO);
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  const requests = [];
  page.on('request', (request) => {
    if (request.method() === 'GET' && request.url().includes('/api/'))
      requests.push(new URL(request.url()).pathname);
  });
  const open = async (link, heading) => {
    await page.locator('.nav-links').getByRole('link', { name: link }).click();
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible();
    await expect(page.getByText(/^Cargando/)).toHaveCount(0);
  };

  await open('Empresas', 'Empresas');
  await open('Productos', 'Productos');
  await open('Inventario', 'Inventario de Productos');
  await open('IA & Auditoría', 'IA y Auditoría Blockchain');
  await expect(page.locator('.audit-status')).toContainText('coincide');
  await open('Empresas', 'Empresas');
  await open('Productos', 'Productos');
  await open('IA & Auditoría', 'IA y Auditoría Blockchain');
  await expect(page.locator('.audit-status')).toContainText('coincide');
  const ledger = '/api/micro/blockchain/ledger';
  expect(requests).toEqual(['/api/empresas/', '/api/productos/', ledger]);

  await page.getByTitle('Sincronizar Ledger').click();
  await expect.poll(() => requests.at(-1)).toBe(ledger);
  expect(requests).toHaveLength(4);
});

test('logging out also ends the session on the server', async ({ page, request }) => {
  await logIn(page, DEMO);
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  const headers = {
    Authorization: `Token ${await page.evaluate(() => localStorage.getItem('token'))}`,
  };
  const profile = 'http://localhost:8000/api/auth/me/';
  expect((await request.get(profile, { headers })).status()).toBe(200);

  const logout = page.waitForResponse('**/api/auth/logout/');
  await page.getByRole('button', { name: 'Salir' }).click();
  await logout;
  await expect(page).toHaveURL('/login');
  expect((await request.get(profile, { headers })).status()).toBe(401);
});

test('a session that the server no longer accepts returns to the login', async ({ page }) => {
  await logIn(page, DEMO);
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  await page.evaluate(() => localStorage.setItem('token', 'revocado'));
  await page.goto('/empresas');
  await expect(page).toHaveURL('/login');
});

test('a visitor registers and manages their own company and product', async ({ page }) => {
  const visitor = { email: `e2e-${RUN}@example.com`, password: 'una-frase-larga-7' };
  page.on('dialog', (dialog) => dialog.accept());

  await page.goto('/register');
  await page.fill('#correo', visitor.email);
  await page.selectOption('#rol', 'Administrador');
  await page.fill('#password', visitor.password);
  await page.fill('#confirmPassword', visitor.password);
  await page.click('button[type=submit]');
  await expect(page.locator('.alert-success')).toContainText('Usuario registrado correctamente');

  await logIn(page, visitor);
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();

  await test.step('creates and edits a company with dots in its NIT', async () => {
    await page.goto('/empresas');
    await page.getByRole('button', { name: 'Registrar Empresa' }).click();
    await page.fill('#nit', NIT);
    await page.fill('#nombre', 'Empresa E2E');
    await page.fill('#direccion', 'Calle 1');
    await page.fill('#telefono', '300');
    await page.click('.modal-content button[type=submit]');
    const row = page.locator('tr', { hasText: NIT });
    await expect(row).toContainText('Creado por ti');

    await row.getByTitle('Editar').click();
    await page.fill('#telefono', '301');
    await page.click('.modal-content button[type=submit]');
    await expect(row).toContainText('301');
  });

  await test.step('creates and edits a product, keeping a price of zero', async () => {
    await page.goto('/productos');
    await page.getByRole('button', { name: 'Registrar Producto' }).click();
    await page.fill('#codigo', CODE);
    await page.fill('#nombre', 'Portátil E2E');
    await page.selectOption('#empresa', NIT);
    await page.fill('#caracteristicas', '16GB');
    await page.click('.modal-content button[type=submit]');
    await expect(page.locator('.modal-content .alert')).toContainText('al menos un precio');
    await page.fill('#precioUSD', '0');
    await page.fill('#precioCOP', '1500');
    await page.fill('#cantidad', '10');
    await page.click('.modal-content button[type=submit]');

    const row = page.locator('tr', { hasText: CODE });
    await row.getByTitle('Editar').click();
    await expect(page.locator('#cantidad')).toHaveCount(0);
    await page.fill('#caracteristicas', '32GB');
    await page.click('.modal-content button[type=submit]');
    await expect(row).toContainText('32GB');
    await expect(row).toContainText('0 USD');
    await expect(row.locator('.cell-number')).toHaveText('10');
  });

  await test.step('registers stock movements and shows their history', async () => {
    const row = page.locator('tr', { hasText: CODE });
    await row.getByRole('button', { name: 'Movimientos' }).click();
    const dialog = page.getByRole('dialog');
    const history = dialog.locator('tbody tr');
    await expect(history).toHaveCount(1);
    await expect(history.first()).toContainText('Registro inicial');

    const register = async (type, quantity, reason) => {
      await page.selectOption('#tipo', type);
      await page.fill('#cantidad', quantity);
      await page.fill('#motivo', reason);
      await dialog.getByRole('button', { name: 'Registrar Movimiento' }).click();
    };
    await register('salida', '11', 'Venta');
    await expect(dialog.locator('.alert')).toContainText('quedan 10');
    await expect(history).toHaveCount(1);

    await register('salida', '4', 'Venta');
    await expect(history).toHaveCount(2);
    await expect(history.first()).toContainText('-4');
    await expect(dialog.locator('.alert')).toHaveCount(0);

    await register('ajuste', '7', 'Conteo físico');
    await expect(history).toHaveCount(3);
    await expect(history.first()).toContainText('+1');
    await expect(dialog.locator('.movement-stock')).toContainText('7');

    await dialog.locator('.modal-actions').getByRole('button', { name: 'Cerrar' }).click();
    await expect(row.locator('.cell-number')).toHaveText('7');
  });

  await test.step('explains why a repeated code is rejected', async () => {
    await page.getByRole('button', { name: 'Registrar Producto' }).click();
    await page.fill('#codigo', CODE);
    await page.fill('#nombre', 'Otro');
    await page.fill('#caracteristicas', 'x');
    await page.fill('#precioUSD', '1');
    await page.click('.modal-content button[type=submit]');
    await expect(page.locator('.modal-content .alert')).toContainText('Ya existe un producto');
    await page.getByRole('button', { name: 'Cancelar' }).click();
  });

  await test.step('finds it in the inventory and downloads the PDF', async () => {
    await page.goto('/inventario');
    await page.getByPlaceholder('Buscar por producto').fill(CODE);
    await expect(page.locator('tbody tr')).toHaveCount(1);
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Descargar PDF' }).click();
    expect((await download).suggestedFilename()).toMatch(/^reporte_inventario_.*\.pdf$/);
  });

  await test.step('the audit records the changes', async () => {
    await page.goto('/copiloto');
    await expect(page.locator('.blockchain-timeline')).toContainText(CODE);
    // 'coincide' alone also covers a chain with old alerts, for example after changing the key
    await expect(page.locator('.audit-status')).toContainText('coincide');
  });

  await test.step('deleting the company also deletes its products', async () => {
    // Through the menu, without reloading: the products already loaded must not appear again
    const menu = page.locator('.nav-links');
    const product = page.locator('tr', { hasText: CODE });
    await page.goto('/productos');
    await expect(product).toHaveCount(1);
    await menu.getByRole('link', { name: 'Empresas' }).click();
    const row = page.locator('tr', { hasText: NIT });
    await row.getByTitle('Eliminar').click();
    await expect(row).toHaveCount(0);
    await menu.getByRole('link', { name: 'Productos' }).click();
    await expect(page.getByRole('heading', { name: 'Productos', exact: true })).toBeVisible();
    await expect(page.getByText('Cargando listado...')).toBeHidden();
    await expect(product).toHaveCount(0);
  });
});
