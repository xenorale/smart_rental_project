import {createServer} from 'vite'
import {createInstrumenter} from 'istanbul-lib-instrument'
import coverage from 'istanbul-lib-coverage'
import {spawn} from 'node:child_process'
import {readdirSync,readFileSync,mkdirSync,mkdtempSync} from 'node:fs'
import {join} from 'node:path'

const map=coverage.createCoverageMap({})
const instrumenter=createInstrumenter({esModules:true,parserPlugins:['jsx']})
const files=new Map()
for(const name of readdirSync('src').filter(n=>/\.jsx?$/.test(n))){
  const path='src/'+name
  files.set(path,instrumenter.instrumentSync(readFileSync(path,'utf8'),path))
  map.addFileCoverage(instrumenter.lastFileCoverage())
}
mkdirSync('.local',{recursive:true})
for(const name of readdirSync('scripts').filter(n=>n.endsWith('.cjs'))){
  const path='scripts/'+name
  instrumenter.instrumentSync(readFileSync(path,'utf8'),path)
  map.addFileCoverage(instrumenter.lastFileCoverage())
}
const dir=mkdtempSync(join(process.cwd(),'.local','coverage-'))
const server=await createServer({server:{port:5198,strictPort:true},plugins:[{
  name:'coverage',enforce:'pre',transform(_,id){
    const path=id.replaceAll('\\','/').split('/').slice(-2).join('/')
    if(files.has(path))return files.get(path)
  }
}]})
await server.listen()
try{
  const child=spawn(process.execPath,['node_modules/@playwright/test/cli.js','test'],{
    stdio:'inherit',env:{...process.env,RENTAL_TEST_URL:'http://127.0.0.1:5198',COVERAGE_DIR:dir}
  })
  const code=await new Promise(resolve=>child.once('exit',resolve))
  for(const name of readdirSync(dir))map.merge(JSON.parse(readFileSync(join(dir,name),'utf8')))
  for(const file of map.files())console.log(file,map.fileCoverageFor(file).toSummary().lines.pct+'%')
  const result=map.getCoverageSummary()
  console.log('Lines',result.lines,'Branches',result.branches)
  if(code!==0 || result.lines.pct<70 || result.branches.pct<70)process.exitCode=1
}finally{await server.close()}
