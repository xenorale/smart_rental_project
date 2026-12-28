import {test as base,expect} from '@playwright/test'
import {writeFileSync} from 'node:fs'
import {join} from 'node:path'

const test=base.extend({
  page:async({page},use,info)=>{
    await use(page)
    if(process.env.COVERAGE_DIR){
      const data=await page.evaluate(()=>window.__coverage__)
      writeFileSync(join(process.env.COVERAGE_DIR,info.testId+'.json'),JSON.stringify(data))
    }
  }
})
export {test,expect}
