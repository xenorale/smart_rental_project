import {test,expect} from './browser.js'

test('сравнение двух домов, цены, приоритеты, карта и история на телефоне',async({page})=>{
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.route('**/api/passport/*',r=>r.fulfill({json:{error:'Нет данных'}}))
  await page.route('**/api/updates/**',r=>r.fulfill({json:{groups:[],checks:[],archived:2}}))
  await page.goto('/')
  const field=page.getByLabel('Адрес',{exact:true})
  for(const name of ['улица Станкевича, 45к1','Кольцовская улица, 10']){
    await field.fill(name)
    await field.press('Enter')
    await expect(page.locator('#report h2')).toHaveText(name)
    await expect(page.locator('.streets .leaflet-tooltip')).toHaveText('Дом')
    await page.getByText('Добавить к сравнению').click()
  }
  await page.getByText(/Что важно рядом/).click()
  await page.locator('.priorities').getByText('Поликлиника').click()
  await page.getByRole('slider').press('ArrowRight')
  await page.getByRole('button',{name:'Сравнить · 2/3'}).click()
  const modal=page.getByRole('dialog')
  await expect(modal.getByRole('rowheader',{name:'Поликлиника'})).toBeVisible()
  await expect(modal.getByText(/11 мин. Измените/)).toBeVisible()
  await modal.getByLabel('Аренда улица Станкевича, 45к1').fill('35000')
  await expect(modal.getByText(/420\s000/)).toBeVisible()
  await page.keyboard.press('Escape')
  await page.setViewportSize({width:390,height:844})
  await page.reload()
  await page.locator('header .saved').click()
  await expect(modal.getByText(/420\s000/)).toBeVisible()
  await modal.getByLabel('Убрать Кольцовская улица, 10').click()
  await modal.getByText('Найти другой дом').click()
  await expect(field).toBeFocused()
  await page.locator('.recent').getByText('улица Станкевича, 45к1').click()
  await expect(page.getByRole('slider')).toHaveValue('11')
  await page.getByText('Очистить историю').click()
  await expect(page.locator('.recent')).toHaveCount(0)
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390)
  expect(errors).toEqual([])
})

test('устаревший адрес и сбой сети не дают открыть чужой отчёт',async({page})=>{
  await page.addInitScript(()=>{
    localStorage.setItem('blizhe.comparison',JSON.stringify([{id:1,name:'Первый'},{id:2,name:'Второй'},{id:3,name:'Третий'}]))
    localStorage.setItem('blizhe.history','{}')
    localStorage.setItem('blizhe.priorities','{"keys":["unknown"],"limit":100}')
  })
  await page.route('**/api/area/1',r=>r.fulfill({json:{name:'Другой дом',places:[]}}))
  await page.route('**/api/area/2',r=>r.abort())
  await page.route('**/api/area/3',r=>r.fulfill({json:{name:'Третий',places:[]}}))
  await page.goto('/')
  await page.locator('header .saved').click()
  const modal=page.getByRole('dialog')
  await expect(modal.getByText('Нет маршрутов')).toBeVisible()
  await expect(modal.getByText('Нет маршрута',{exact:true})).toHaveCount(4)
  await expect(modal.locator('tbody tr').first().getByText('Нет данных')).toHaveCount(2)
  for(const name of ['Первый','Второй']){
    await expect(modal.getByRole('button',{name,exact:true})).toBeDisabled()
    await modal.getByLabel('Убрать '+name).click()
  }
  await modal.getByLabel('Убрать Третий').click()
  await expect(modal).toHaveCount(0)
  await expect(page.locator('header .saved')).toHaveCount(0)
})

test('три дома на телефоне, цены при сбое, повторный запрос и разница за год',async({page})=>{
  await page.setViewportSize({width:390,height:844})
  const homes=[
    {id:1,name:'улица Владимира Невского, 48 с3',rent:'30000'},
    {id:1,name:'Повтор'},
    {id:-1,name:'Недействительный'},
    {id:2,name:'Кольцовская улица, 10',rent:'-90000'},
    {id:3,name:'улица Станкевича, 45к1',rent:'0'}
  ]
  await page.addInitScript(data=>localStorage.setItem('blizhe.comparison',JSON.stringify(data)),homes)
  let failed=false
  await page.route('**/api/area/*',r=>{
    const id=Number(r.request().url().split('/').pop())
    if(id===1 && !failed){failed=true;return r.fulfill({status:503,json:{}})}
    return r.fulfill({json:{name:homes.find(h=>h.id===id).name,places:[
      {kind:'pharmacy',minutes:4,name:'Фармия',route:'https://yandex.ru/maps/'}
    ]}})
  })
  await page.goto('/')
  await page.locator('header .saved').click()
  const modal=page.getByRole('dialog')
  await expect(modal.getByText('Повторить')).toBeVisible()
  await expect(modal.getByText(/360\s000 ₽/).first()).toBeVisible()
  const rents=modal.locator('input')
  await expect(rents).toHaveCount(3)
  await expect(rents.nth(1)).toHaveValue('')
  await rents.nth(1).fill('37 500')
  await expect(rents.nth(1)).toHaveValue('37500')
  await rents.last().fill('')
  await expect(modal.getByText(/\+ 90\s000 ₽/)).toBeVisible()
  await modal.getByText('Повторить').click()
  await expect(modal.getByText('Фармия')).toHaveCount(3)
  await expect(rents.first()).toHaveValue('30000')
  await expect(rents.nth(1)).toHaveValue('37500')
  for(const width of [390,320,768,1440]){
    await page.setViewportSize({width,height:844})
    expect(await modal.evaluate(e=>e.scrollWidth-e.clientWidth)).toBeLessThanOrEqual(1)
  }
})
