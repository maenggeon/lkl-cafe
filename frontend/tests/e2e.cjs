const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const base = process.env.E2E_BASE_URL || 'http://localhost:8080';
const output = path.resolve(__dirname, '../test-results');
fs.mkdirSync(output, {recursive:true});
const run = Date.now().toString(36);
const login = 'e2e'+run;
const errors=[];
(async()=>{
  const browser=await chromium.launch({headless:true,...(process.env.E2E_BROWSER_CHANNEL?{channel:process.env.E2E_BROWSER_CHANNEL}:{})});
  const context=await browser.newContext({viewport:{width:1440,height:1000}});
  const page=await context.newPage();
  page.setDefaultTimeout(12000);
  page.on('pageerror',e=>errors.push(e.message));
  const dialog=()=>page.getByRole('dialog');
  async function navigate(view){await page.locator(`#nav a[href="#${view}"]`).click();await page.waitForFunction(()=>!document.querySelector('main .loading'));}
  async function submit(name){await dialog().getByRole('button',{name,exact:true}).click();}
  async function closed(){await dialog().waitFor({state:'hidden'});}
  async function search(target,form,button,text,card){
    for(let i=0;;i++){
      await target.locator(form+' [name="q"]').fill(text);await target.locator(form).getByRole('button',{name:button,exact:true}).click();
      try{await card.waitFor({timeout:4000});return;}catch(e){if(i===2)throw e;}
    }
  }
  try{
    await page.goto(base);await page.getByRole('heading',{name:'오늘의 원두를 만나보세요'}).waitFor();
    const advanced=page.locator('#bean-filter details');assert.equal(await advanced.evaluate(el=>el.open),false);await advanced.locator('summary').click();await advanced.locator('[name="roast_level"] option[value="라이트"]').waitFor();assert.equal(await advanced.locator('[name="roast_level"]').isVisible(),true);assert.equal(await advanced.locator('[name="process"] option[value="워시드"]').count(),1);assert.equal(await advanced.locator('[name="country"]').count(),0);const advancedColumns=await advanced.locator('.bean-advanced-fields').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').map(Number.parseFloat));assert.equal(advancedColumns.length,2);assert.ok(Math.abs(advancedColumns[0]-advancedColumns[1])<1);await advanced.locator('summary').click();assert.equal(await advanced.evaluate(el=>el.open),false);
    const searchWidths=await page.locator('.bean-search-fields').evaluate(el=>[...el.children].map(child=>child.getBoundingClientRect().width));assert.ok(searchWidths[0]/searchWidths[1]>2.8 && searchWidths[0]/searchWidths[1]<3.2);
    await page.getByRole('button',{name:'원두 상세',exact:true}).first().click();await dialog().getByText('원산지',{exact:true}).waitFor();await dialog().getByRole('button',{name:'닫기',exact:true}).first().click();
    await page.screenshot({path:path.join(output,'desktop-beans.png'),fullPage:true});
    await navigate('recipes');await page.getByRole('button',{name:'상세 · 구매',exact:true}).first().click();await dialog().getByRole('button',{name:'♡ 좋아요',exact:true}).click();await dialog().locator('[data-modal-error]').filter({hasText:'로그인 후 사용할 수 있습니다.'}).waitFor();await dialog().getByRole('button',{name:'닫기',exact:true}).first().click();
    await page.locator('#auth').getByRole('button',{name:'회원가입',exact:true}).click();
    for(const [name,value] of Object.entries({login_id:login,password:'password123!',name:'브라우저 검증',phone:'010-1111-2222',email:login+'@example.com'}))await dialog().locator(`[name="${name}"]`).fill(value);
    await submit('가입하기');await closed();await page.getByRole('heading',{name:'마이페이지',exact:true}).waitFor();
    await page.getByRole('button',{name:'배송지 추가'}).click();
    await page.route('https://t1.kakaocdn.net/mapjsapi/bundle/postcode/prod/postcode.v2.js',route=>route.fulfill({status:200,contentType:'application/javascript',body:`window.kakao={Postcode:class{constructor(options){this.options=options}embed(element){element.innerHTML='<button type="button" data-pick-address>주소 선택</button>';element.querySelector('button').onclick=()=>this.options.oncomplete({zonecode:'13494',address:'경기 성남시 분당구 판교역로 166',roadAddress:'경기 성남시 분당구 판교역로 166',jibunAddress:'경기 성남시 분당구 백현동 532',bname:'백현동',buildingName:'카카오 판교 아지트',apartment:'Y',userSelectedType:'R'});this.options.onresize({height:420})}}};`}));
    await dialog().getByRole('button',{name:'주소 검색',exact:true}).click();await dialog().getByRole('button',{name:'주소 선택'}).click();
    for(const [name,value] of Object.entries({postcode:'13494',road_address:'경기 성남시 분당구 판교역로 166',jibun_address:'경기 성남시 분당구 백현동 532',extra_address:'(백현동, 카카오 판교 아지트)'}))assert.equal(await dialog().locator(`[name="${name}"]`).inputValue(),value);
    for(const [name,value] of Object.entries({name:'검증 배송지',receiver:'브라우저 검증',phone:'010-1111-2222',detail_address:'101호'}))await dialog().locator(`[name="${name}"]`).fill(value);
    await submit('배송지 저장');await closed();await page.getByRole('heading',{name:'검증 배송지 기본 배송지'}).waitFor();
    await navigate('recipes');await page.getByRole('button',{name:'레시피 만들기'}).click();await dialog().locator('[name="title"]').fill('E2E 블렌드 '+run);
    const composition=dialog().locator('.composition-row');await composition.nth(0).locator('[name="bean_id"]').selectOption('1');await composition.nth(1).locator('[name="bean_id"]').selectOption('2');
    await composition.nth(1).locator('[name="ratio"]').fill('40');await submit('레시피 등록');await dialog().locator('.form-error').filter({hasText:'배합 합계 100%'}).waitFor();await composition.nth(1).locator('[name="ratio"]').fill('50');
    await submit('레시피 등록');await closed();
    const card=page.locator('.card').filter({has:page.getByRole('heading',{name:'E2E 블렌드 '+run,exact:true})});const findCard=()=>search(page,'#recipe-filter','조회','E2E 블렌드 '+run,card);await findCard();await card.getByRole('button',{name:'♡ 좋아요',exact:true}).click();await card.getByRole('button',{name:'♥ 좋아요 취소',exact:true}).waitFor();
    await page.reload();await findCard();await card.getByRole('button',{name:'♥ 좋아요 취소',exact:true}).waitFor();await card.getByRole('button',{name:'♥ 좋아요 취소',exact:true}).click();await card.getByRole('button',{name:'♡ 좋아요',exact:true}).waitFor();
    await card.getByRole('button',{name:'상세 · 구매'}).click();await dialog().locator('[name="quantity"]').fill('2');await submit('장바구니 담기');await closed();
    await page.getByRole('heading',{name:'장바구니',exact:true}).waitFor();await page.locator('.cart-item').waitFor();
    await page.locator('.cart-item [name="quantity"]').fill('3');await page.getByRole('button',{name:'변경',exact:true}).click();await page.waitForFunction(()=>document.querySelector('.cart-item [name="quantity"]')?.value==='3');
    await page.screenshot({path:path.join(output,'desktop-cart.png'),fullPage:true});
    await page.getByRole('button',{name:'주문하기',exact:true}).click();await dialog().getByRole('heading',{name:'주문 상세',exact:true}).waitFor();assert.match(await dialog().innerText(),/E2E 블렌드/);assert.match(await dialog().innerText(),/주문 접수/);const orderNo=await dialog().locator('.eyebrow').innerText();await dialog().getByRole('button',{name:'닫기',exact:true}).click();
    await navigate('cart');await page.getByText('장바구니가 비어 있습니다.',{exact:true}).waitFor();
    await page.route('**/api/nl2sql',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'자연어 조회를 사용하려면 LLM_API_KEY를 설정해 주세요.'})}));
    await navigate('ask');await page.locator('[name="question"]').fill('원두 목록');await page.getByRole('button',{name:'질문하기',exact:true}).click();await page.locator('.form-error').filter({hasText:/LLM_API_KEY/}).waitFor();
    await page.locator('#auth').getByRole('button',{name:'로그아웃'}).click();await page.locator('#auth').getByRole('button',{name:'로그인',exact:true}).waitFor();
    await page.locator('#auth').getByRole('button',{name:'로그인',exact:true}).click();await dialog().locator('[name="login_id"]').fill('admin');await dialog().locator('[name="password"]').fill(process.env.E2E_ADMIN_PASSWORD||'admin1234!');await submit('로그인');await closed();
    await navigate('admin');await page.getByRole('button',{name:'주문 관리',exact:true}).waitFor();
    for(const name of ['사업자 승인','회원 관리','원두 관리','옵션 관리','레시피 관리','매출 · 판매 통계']){await page.getByRole('button',{name,exact:true}).click();await page.waitForFunction(()=>!document.querySelector('[data-admin-content] .loading'));assert.equal(await page.getByRole('heading',{name:'화면을 불러오지 못했습니다'}).count(),0);}
    await page.screenshot({path:path.join(output,'desktop-admin.png'),fullPage:true});
    // 동일 브라우저 UI의 별도 세션으로 사업자 승인과 즉시 가격 반영 검증.
    const bizContext=await browser.newContext({viewport:{width:1280,height:900}});
    const biz=await bizContext.newPage();biz.setDefaultTimeout(12000);biz.on('pageerror',e=>errors.push(e.message));
    await biz.goto(base);await biz.locator('#auth').getByRole('button',{name:'회원가입',exact:true}).click();
    const bd=biz.getByRole('dialog');await bd.locator('[name="member_type"]').selectOption('BUSINESS');
    for(const [name,value] of Object.entries({login_id:'biz'+run,password:'password123!',name:'사업자 검증',phone:'010-3333-4444',email:'biz'+run+'@example.com',biz_reg_no:run,biz_name:'E2E 카페 '+run,ceo_name:'대표 검증'}))await bd.locator(`[name="${name}"]`).fill(value);
    await bd.getByRole('button',{name:'가입하기',exact:true}).click();await bd.waitFor({state:'hidden'});await biz.getByText('승인 대기',{exact:true}).waitFor();
    await biz.locator('#nav a[href="#beans"]').click();const eth=biz.locator('.bean-card').filter({has:biz.getByRole('heading',{name:'에티오피아 예가체프',exact:true})});const findBean=()=>search(biz,'#bean-filter','검색','에티오피아 예가체프',eth);await findBean();await eth.getByText('55원',{exact:false}).waitFor();assert.equal(await eth.getByText('사업자 가격',{exact:false}).count(),0);
    await page.getByRole('button',{name:'사업자 승인',exact:true}).click();const businessRow=page.locator('tr').filter({hasText:'E2E 카페 '+run});await businessRow.getByRole('button',{name:'승인',exact:true}).click();await businessRow.waitFor({state:'hidden'});
    await biz.reload();await findBean();await eth.getByText('45원',{exact:false}).waitFor();await eth.getByText('사업자 가격',{exact:false}).waitFor();assert.equal(await biz.locator('#nav a[href="#admin"]').count(),0);
    await page.getByRole('button',{name:'주문 관리',exact:true}).click();
    for(const name of ['상품 준비 처리','배송 중 처리','배송 완료 처리']){const row=page.locator('tr').filter({hasText:orderNo});await row.getByRole('button',{name,exact:true}).click();await submit('확인');await closed();}
    await page.locator('tr').filter({hasText:orderNo}).getByText('배송 완료',{exact:true}).waitFor();
    await page.getByRole('button',{name:'옵션 관리',exact:true}).click();await page.getByRole('button',{name:'분쇄도 추가',exact:true}).click();await dialog().locator('[name="name"]').fill('E2E 분쇄 '+run);await dialog().getByLabel('사용 가능',{exact:true}).uncheck();await submit('옵션 저장');await closed();
    const optionRow=page.locator('tr').filter({hasText:'E2E 분쇄 '+run});await optionRow.getByText('비활성',{exact:true}).waitFor();await optionRow.getByRole('button',{name:'수정',exact:true}).click();await dialog().getByLabel('사용 가능',{exact:true}).check();await submit('옵션 저장');await closed();await optionRow.getByText('활성',{exact:true}).waitFor();
    await optionRow.getByRole('button',{name:'수정',exact:true}).click();await dialog().getByLabel('사용 가능',{exact:true}).uncheck();await submit('옵션 저장');await closed();
    await page.getByRole('button',{name:'원두 관리',exact:true}).click();await page.getByRole('button',{name:'원두 등록',exact:true}).click();await dialog().getByLabel('이름',{exact:true}).fill('E2E 원두 '+run);await dialog().getByLabel('일반가 (원/g)',{exact:true}).fill('10');await dialog().getByLabel('사업자가 (원/g)',{exact:true}).fill('8');await submit('상품 저장');await closed();
    const beanRow=page.locator('tr').filter({hasText:'E2E 원두 '+run});await beanRow.getByRole('button',{name:'상품 수정'}).click();await dialog().getByLabel('판매 상태',{exact:true}).selectOption('ENDED');await submit('상품 저장');await closed();await beanRow.getByText('단종',{exact:true}).waitFor();
    assert.equal(await biz.locator('#nav a[href="#account"]').count(),0);await biz.locator('#auth a[href="#account"]').click();await biz.locator('#profile-form [name="name"]').fill('사업자 정보 변경');await biz.getByRole('button',{name:'내 정보 저장',exact:true}).click();await biz.locator('#auth a[href="#account"]').getByText('사업자 정보 변경님',{exact:true}).waitFor();
    await biz.locator('#business-form [name="biz_name"]').fill('E2E 재신청 '+run);await biz.getByRole('button',{name:'사업자 정보 재신청',exact:true}).click();await biz.getByText('승인 대기',{exact:true}).waitFor();
    await biz.locator('#nav a[href="#beans"]').click();await findBean();await eth.getByText('55원',{exact:false}).waitFor();assert.equal(await eth.getByText('사업자 가격',{exact:false}).count(),0);
    await bizContext.close();
    await page.setViewportSize({width:390,height:844});await navigate('beans');await page.screenshot({path:path.join(output,'mobile-beans.png'),fullPage:true});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false,'mobile horizontal overflow');
    assert.deepEqual(errors,[],'browser runtime errors');
    console.log(JSON.stringify({passed:true,login,checks:['catalog','register','address','recipe','persistent like/unlike','cart edit','checkout','order history','LLM missing-key message','admin menus','business approval/wholesale/reapplication','order progression','option deactivate/reactivate','bean create/update','profile update','mobile layout'],screenshots:output}));
  }catch(e){await page.screenshot({path:path.join(output,'failure.png'),fullPage:true});console.error(await page.locator('body').innerText());throw e;}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
