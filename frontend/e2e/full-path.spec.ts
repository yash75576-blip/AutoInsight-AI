import { expect, test } from '@playwright/test'

/** Made-up houses. Price bends upwards with area, and tax is calculated from the price. */
function houses(rows = 240): Buffer {
  let seed = 1
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  const lines = Array.from({ length: rows }, (_, row) => {
    const area = 40 + 160 * random()
    const noise = (random() + random() + random() - 1.5) * 120
    const price = (area * area) / 50 + noise + 150
    const city = ['Pune', 'Delhi', 'Mysuru'][Math.floor(3 * random())]
    const zone = 1 + Math.floor(4 * random())
    const tax = price * 0.05 + random() / 4
    return [`H${row}`, area.toFixed(1), city, zone, price.toFixed(1), tax.toFixed(3)].join(',')
  })
  return Buffer.from(['house_id,area,city,zone,price,tax', ...lines].join('\n') + '\n')
}

const csv = (name: string, buffer: Buffer) => ({ name, mimeType: 'text/csv', buffer })

test('from a file to a diagnosis and a report', async ({ page }) => {
  await page.goto('/')
  await page.setInputFiles('input[type=file]', csv('houses.csv', houses()))

  // The profile warns about the ID and asks about zone, which the user corrects.
  await expect(page.getByRole('heading', { name: 'houses.csv' })).toBeVisible()
  await expect(page.getByText('house_id: This looks like an ID.')).toBeVisible()
  await expect(page.getByText('zone only holds the whole numbers 1 to 4')).toBeVisible()
  await page.getByLabel('Type of zone').first().selectOption('Category')
  await expect(page.getByText('You chose this type')).toBeVisible()
  await expect(page.getByText('zone only holds the whole numbers')).toHaveCount(0)

  await page.getByRole('button', { name: 'Choose what to predict' }).click()
  await page.getByLabel('Column to predict').selectOption('price')
  await expect(page.getByLabel('It is an amount (regression)')).toBeChecked()
  await expect(page.getByLabel('house_id (ID)')).toBeDisabled()
  await page.getByLabel('Rounds of scoring').selectOption('3')
  await page.getByRole('button', { name: 'Compare the models' }).click()

  // tax gives the answer away, and only the user can say so.
  const train = page.getByRole('button', { name: 'Train the models' })
  await expect(page.getByText('tax predicts price almost perfectly')).toBeVisible()
  await expect(train).toBeDisabled()
  await page.getByLabel('No, so leave it out').check()
  await train.click()

  await expect(page.getByText(/predicts price best, with an average RMSE of/)).toBeVisible()
  await expect(page.getByRole('heading', { name: /Curved relationship/ })).toContainText(
    'Deal with this first',
  )
  await expect(page.getByRole('cell', { name: 'Problem gone' }).first()).toBeVisible()

  await page.getByRole('button', { name: 'Open the locked rows' }).click()
  await expect(page.getByText(/On the locked test rows/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Open again anyway' })).toBeVisible()

  const [report] = await Promise.all([
    page.waitForEvent('popup'),
    page.getByRole('link', { name: 'Open the report' }).click(),
  ])
  await expect(report.getByRole('heading', { name: 'Predicting price' })).toBeVisible()
  await expect(report.getByText('Not known when predicting')).toBeVisible()
})

test('a file that cannot be used is explained, and training can be cancelled', async ({ page }) => {
  await page.goto('/')
  await page.setInputFiles('input[type=file]', csv('empty.csv', Buffer.from('a,b\n')))
  await expect(page.getByRole('alert')).toHaveText(
    'This file has column names but no rows of data.',
  )

  await page.setInputFiles('input[type=file]', csv('many.csv', houses(20_000)))
  await page.getByRole('button', { name: 'Choose what to predict' }).click()
  await page.getByLabel('Column to predict').selectOption('price')
  await page.getByLabel('tax').uncheck()
  await page.getByRole('button', { name: 'Compare the models' }).click()
  await expect(page.getByText(/Training Random forest/)).toBeVisible()
  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect(page.getByText('You cancelled this run.')).toBeVisible({ timeout: 5_000 })

  await page.getByRole('button', { name: 'Make other choices' }).click()
  await expect(page.getByLabel('Column to predict')).toHaveValue('price')
  await expect(page.getByLabel('area')).toBeChecked()
  await expect(page.getByLabel('tax')).not.toBeChecked()
})

test('an example finds its problem, and can be deleted again', async ({ page }) => {
  await page.goto('/')
  const card = page.getByRole('listitem').filter({ hasText: 'How tall is someone?' })
  await card.getByRole('button', { name: 'Try this example' }).click()

  // The note says which row is wrong, and the app finds the same one by itself.
  await expect(page.getByText('Line 13 says that a woman weighs 166 kg')).toBeVisible()
  await expect(page.getByRole('heading', { name: /A few rows decide/ })).toContainText(
    'Deal with this first',
  )
  await expect(page.getByText('with the header as line 1: 13.')).toBeVisible()
  await page.getByRole('link', { name: 'Make other choices' }).click()
  await expect(page.getByLabel('Column to predict')).toHaveValue('height')
  await expect(page.getByLabel('repht')).not.toBeChecked()

  await page.goto('/')
  const run = page.getByRole('link', { name: 'Predicting height' })
  const file = page.getByRole('link', { name: 'heights.csv' })
  const sure = page.getByRole('dialog').getByRole('button', { name: 'Delete' })
  await page.getByRole('button', { name: 'Delete the run that predicts height' }).click()
  await page.getByRole('button', { name: 'Keep it' }).click()
  await expect(run).toBeVisible()
  await page.getByRole('button', { name: 'Delete the run that predicts height' }).click()
  await sure.click()
  await expect(run).toHaveCount(0)
  await page.getByRole('button', { name: 'Delete heights.csv' }).click()
  await sure.click()
  await expect(file).toHaveCount(0)
})
