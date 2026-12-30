// Local regression after scripts.road_art. No game, drives or network data.
import {strict as assert} from "node:assert";
import {createRequire} from "node:module";
import {mkdir} from "node:fs/promises";
const require=createRequire(import.meta.url);
const {chromium}=require(process.env.TOUGE_PLAYWRIGHT||"playwright");
const base="http://127.0.0.1:8711/";
const dest=".work/reviews/art-pass/sections/";
await mkdir(dest,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.TOUGE_BROWSER||undefined,
  args:["--enable-gpu","--use-angle=d3d11","--ignore-gpu-blocklist"]});
try{
  const page=await browser.newPage({viewport:{width:1330,height:940}});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text());});
  const hit=async id=>page.click("#"+id);
  const snap=name=>page.screenshot({path:dest+name+".jpg",quality:92});
  const waitForStrip=async()=>{
    await page.waitForFunction(()=>document.querySelector("#status").hidden||
      !/^(Reading|Checking|Locating)/.test(document.querySelector("#status").textContent));
    assert(await page.isVisible("#strip"),await page.locator("#status").innerText());
  };
  await page.goto(base+"art-routes.html");
  await page.waitForSelector("#page:not([hidden])");
  const names=await page.locator("#route option").evaluateAll(list=>list.map(n=>n.value));
  const clips=[];
  for(const key of names){
    await page.selectOption("#route",key);
    await page.waitForSelector("#page:not([hidden])");
    assert.equal(await page.inputValue("#route"),key);
    await hit("prev");await hit("next");
    if(await page.isVisible("#open")&&(await page.getAttribute("#open","href")).includes("art-strip.html"))clips.push(key);
    if(key==="hakone")await snap("profile");
  }
  console.log(names.length,"projects",clips.length,"sections");
  assert(clips.length>0);
  await page.goto(base+"art-strip.html?project="+clips[0]);
  await waitForStrip();
  for(const key of clips){
    await page.selectOption("#route",key);
    await waitForStrip();
    if(await page.isVisible("#folds")){
      await page.selectOption("#hold","0");
      await page.waitForFunction(()=>document.querySelector("#angle").value==="free");
      await snap(key+"-hold");
      await page.selectOption("#route",key);
      await waitForStrip();
    }
    await page.selectOption("#angle","forward");
    await page.click('[data-compare="50"]');
    await hit("next");
    await snap(key);
    await page.selectOption("#angle","right");
    await page.click('[data-compare="0"]');
    await snap(key+"-bank");
    await page.selectOption("#angle","left");
    await page.check("#mask");
    await snap(key+"-mask");
    await page.uncheck("#mask");
    const start=+await page.inputValue("#metres");
    await hit("play");
    await page.waitForFunction(x=>+document.getElementById("metres").value>x+.6,start);
    await hit("play");
    assert.equal(await page.evaluate(()=>document.querySelector("#canvas").getContext("webgl2").getError()),0);
    console.log("Stepped",key,await page.locator("#facts").textContent());
  }
  await page.setViewportSize({width:390,height:844});
  await page.selectOption("#angle","plan");await page.click('[data-compare="50"]');
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await snap("mobile");
  await hit("profile");
  await page.waitForSelector("#page:not([hidden])");
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await snap("mobile-profile");
  await page.route("**/section.bin",r=>r.fulfill({body:"bad"}));
  await hit("open");
  await page.waitForFunction(()=>document.querySelector("#status")?.textContent.includes("another review"));
  assert(!await page.isVisible("#strip"));
  assert.deepEqual(errors,[]);
  console.log("The altered strip was held");
}finally{await browser.close();}
