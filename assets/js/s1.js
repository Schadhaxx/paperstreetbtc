/* Article auto-index (19 Dec 2026): home article cards are generated
   from assets/articles.json (manifest order = page order), replacing the
   four hand-written cards that used to live in index.html. Publishing an
   article = add a manifest entry (top = first) + cover images; no
   index.html edit, no pin bump (manifest is fetched no-cache).
   Fallback: if the manifest fetch fails, times out, or fails validation,
   the embedded FALLBACK snapshot below renders instead, so the section
   is never blank. FALLBACK is a safety net for the articles live at
   build time only -- it does NOT need updating when a new article is
   added to the manifest (the manifest is the source of truth).
   The read-on-website modal (formerly all of s1.js) is preserved, now
   via event delegation so it works for generated cards. */
(function () {
  var FALLBACK = [
  {
    "slug": "canada-monetary-policy",
    "date": "9 Oct 2026",
    "title": "An alternative vision for Canadian monetary policy",
    "excerpt": "Keep the loonie as tax currency and shock absorber. Recognize US-regulated dollar stablecoins for US-dollar debts. Treat Bitcoin used as money, payroll, invoices, and settlement as currency, not a taxable disposition. No pegs. No federal Bitcoin reserve.",
    "xUrl": "https://x.com/i/article/2108571645866606592",
    "cover": {
      "src": "assets/articles/canada-monetary-policy.jpg",
      "alt": "An alternative vision for Canadian monetary policy",
      "width": 1250,
      "height": 500,
      "webpSrcset": "assets/img/canada-monetary-policy-600.webp 600w, assets/img/canada-monetary-policy-1168.webp 1168w",
      "sizes": "(max-width: 640px) 100vw, 640px"
    },
    "bodyHtml": "<h4 class=\"article-subhead\">The frame that loses the room</h4>\n<p>A mainstream economist or portfolio manager does not need to bet on the end of fiat to take Bitcoin seriously. The gold-bug narrative demands exactly that: hyperbitcoinization is coming soon and sudden, the central bank is the enemy, and any year the Bank of Canada hits its inflation target is merely a delay. That frame is off-putting because it asks people with real mandates and real portfolios to adopt a collapse as the price of admission. It misses how Bitcoin actually improves the world while the loonie is still the wage and tax currency.</p>\n<h4 class=\"article-subhead\">Friedman: the exit as a rule</h4>\n<p>The better frame is Friedman’s. A rule beats discretion. Bitcoin’s fixed issuance path is already written in a way no Ottawa committee can amend. It is not Canada’s k-rule, but it functions like an external benchmark. When Bitcoin use is taxed as a capital gain, the exit is legal but clumsy, so the Bank barely feels the pressure. Liberalize the transaction. Treat spending, payroll, and settlement in Bitcoin as currency use, not a disposition. A loose loonie policy then shows up immediately as people walking out the door. The issuer has a real incentive to behave as if a rule were binding. That is a k-rule result produced by competition, not by a new memo at the Bank.</p>\n<h4 class=\"article-subhead\">The US dollar stablecoin</h4>\n<p>The same mechanism works against the US dollar. The regulated dollar stablecoin already exists in the United States. Canada does not need to invent one, and Canadian banks do not need to issue it or warehouse the reserves. Use the product Washington has already approved. A recognition rule is the update: a par-redeemable, US-regulated dollar stablecoin can settle a debt already written in US dollars. About seven in ten goods exports go south. Two-thirds of liquid reserves are already in dollars. Letting that stablecoin clear here is catching the statute up to the invoice. Canada stays a price taker on the instrument and keeps the loonie as the shock absorber. It is not full dollarization. It is just a practical policy for Canadians.</p>\n<h4 class=\"article-subhead\">The shock absorber</h4>\n<p>The loonie tends to fall when the prices of the things Canada sells fall, and rise when those prices rise. Oil is the clean example. The same move reaches metals, lumber, potash, and a wide set of exports.</p>\n<p>A firm paid in US dollars and paying wages in loonies gets part of a cheaper sale back at the border. A cheaper loonie also makes other exports easier to sell, so a region that missed the price hit can pick up some of the slack. Without that move, the shock lands on layoffs and wage cuts. Imports cost more. That is the price of the absorber, and it is still smaller than taking the whole hit in jobs.</p>\n<p>Full dollarization removes the move. The wage is in US dollars too, so a cheaper export price is just a cheaper export price. The three-way book does not make that trade. The loonie still floats. A US-regulated dollar stablecoin can settle the invoice. Bitcoin is there for anyone who wants a stock neither government prints. The paycheck can stay in loonies. The invoice can clear in dollars. The savings can leave both.</p>\n<h4 class=\"article-subhead\">Cobb-Douglas: a level, not a takeoff</h4>\n<p>This is a level shift, not a faster growth rate. Output is Y = AK^α L^(1-α), with α about one third. It comes from technology, capital, and labour. Canada borrows at a world rate, so the hurdle on a new project is set abroad.</p>\n<p>Two costs sit on top of that hurdle. One is the capital-gains tax on using Bitcoin. The other is a US-dollar invoice that can only be settled in a foreign account. Canada is an exporting country, so those switches are routine, not exotic. The extra cost is a toll. The projects that die under a toll, even though the real return was already high enough, are a deadweight loss. Fewer projects get built than the economics justify.</p>\n<p>Take those costs off and more projects get built. The capital stock gets a little deeper. The return on the next plant eases back toward the world rate. That is normal. More capital against the same required return means the next unit earns a bit less.</p>\n<p>Bitcoin held as savings is not a machine. It does not count as capital. The help is simpler than that. Payroll and settlement can book in Canada, because a payment is no longer a tax event. And the profit those projects earn is harder to water down, because a household can leave either printer. Growth each year is still population plus productivity. The statute does not build the plant. It gets a toll out of the way.</p>\n<h4 class=\"article-subhead\">Who holds it</h4>\n<p>This is Bitcoin as a micro tool for independent economic actors: households, firms, pensions, provinces, municipalities, reserves, and companies. They can hold it as their own private check on the loonie or the dollar. Ottawa and the Bank of Canada do not need a Bitcoin reserve. Nothing is backed by Bitcoin. Self-custody stays protected. Banks and fintechs can build on the rail without a public mandate to hold it.</p>\n<h4 class=\"article-subhead\">Geography</h4>\n<p>Canada’s best advantage is still geography. We sit next to the world’s largest customer and the deepest capital market. Prosperity comes from competing hard on that relationship, not from retaliation or from pretending the loonie is the only money that counts. Bitcoin does not replace that relationship. It strengthens the hand of anyone who wants a fixed-supply savings asset alongside it.</p>\n<h4 class=\"article-subhead\">The status quo has a constituency</h4>\n<p>A lot of mainstream opinion still treats the loonie, as it is now, as the safe answer. Canadian nationalism can make that feel like the patriotic answer too. Both slow the change down.</p>\n<p>Some people in Canada do lose if the toll comes off. A bank that lives off the foreign account. A desk that lives off the tax filing. A gatekeeper whose product is the friction. That loss is real. It is not the same thing as a loss for the country. Clearance, payroll, and custody can book here instead of somewhere else. Households get a door. The float stays. Canada is better off on net.</p>\n<p>You can keep the loonie without charging people to use the other two.</p>\n<h4 class=\"article-subhead\">The proposal</h4>\n<p>The proposal is therefore modest on purpose. Keep the loonie as tax currency and shock absorber. Recognize US-regulated dollar stablecoins for US-dollar debts. Do not issue or custody a made-in-Canada dollar stablecoin. Treat Bitcoin used as money, payroll, invoices, and settlement, as currency, not a taxable disposition. No pegs. No federal Bitcoin reserve. No forced acceptance.</p>\n<h4 class=\"article-subhead\">Closing thoughts</h4>\n<p>Long the door. Flat the prophecy. The exit makes dramatic endings less likely, not more. It simply raises the cost of bad policy while the real work, building plants, skills, and competitive industries, continues.</p>\n        <p class=\"xnote\"><a href=\"https://x.com/PaperstreetBTC\" target=\"_blank\" rel=\"noreferrer noopener\">Follow us on X at Paper Street BTC</a></p>\n        <div class=\"xpill-wrap\"><a class=\"xpill\" href=\"https://x.com/PaperstreetBTC\" target=\"_blank\" rel=\"noreferrer noopener\" aria-label=\"Follow @PaperstreetBTC on X\"><span class=\"xf-owl\" aria-hidden=\"true\"><picture><source type=\"image/webp\" srcset=\"assets/img/owl-220.webp\"><img src=\"assets/img/owl-220.png\" alt=\"\" width=\"30\" height=\"30\" loading=\"lazy\"></picture></span><span class=\"xf-ps\" aria-hidden=\"true\">Paperstreet</span><span class=\"xf-x\"><svg viewBox=\"0 0 24 24\" width=\"22\" height=\"22\" aria-hidden=\"true\" focusable=\"false\" fill=\"currentColor\"><path d=\"M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z\"/></svg></span></a></div>"
  },
  {
    "slug": "volatility-dollar",
    "date": "30 Sep 2026",
    "title": "Bitcoin isn’t too volatile. You’re using the wrong yardstick.",
    "excerpt": "Volatility is not a property of Bitcoin. It is a property of the pair. As long as prices, wages, and contracts are written in dollars, you are watching a fixed-supply rule get marked against a credit-elastic stock.",
    "xUrl": "https://x.com/i/article/2105418734164725760",
    "cover": {
      "src": "assets/articles/volatility-dollar.jpg",
      "alt": "Bitcoin isn’t too volatile. You’re using the wrong yardstick.",
      "width": 1250,
      "height": 500,
      "webpSrcset": "assets/img/volatility-dollar-600.webp 600w, assets/img/volatility-dollar-1168.webp 1168w",
      "sizes": "(max-width: 640px) 100vw, 640px"
    },
    "bodyHtml": "<h4 class=\"article-subhead\"><em>A mainstream economic framework</em></h4>\n<p><strong>Bitcoin isn’t too volatile. You’re using the wrong yardstick.</strong></p>\n<p>Mainstream economists keep repeating the same sentence: Bitcoin is too volatile to be money. They are measuring the wrong thing. Volatility is not a property of Bitcoin. It is a property of the pair. As long as prices, wages, and contracts are written in dollars, you are watching a fixed-supply rule get marked against a credit-elastic stock. That cross-rate will keep moving. That is not a bug in Bitcoin. That is the test.</p>\n<h4 class=\"article-subhead\">Two policies, one price</h4>\n<p>Bitcoin has a monetary rule: a capped supply, issuance that declines on a schedule, no committee that can print. The dollar has an authority: rates, QE and QT, deficits, bank credit, M2. U.S. M2 is now about $23 trillion and growing again. The large-economy money stock is in the $100 trillion range. Bitcoin’s entire market is still a sliver of that.</p>\n<p>The BTC/USD price is the market equating those two stocks every second. There is no peg. There is no official bid. Discovery is public. A managed currency hides the adjustment in reserves, inflation, or capital controls. Bitcoin puts the whole adjustment in the price. Of course the pair looks lively. Gold looked “volatile” after 1971 for the same reason: the metal did not suddenly become erratic. The unit it was quoted in started to float.</p>\n<h4 class=\"article-subhead\">Money does three jobs — not all at once</h4>\n<p>Textbooks give money three functions: store of value, medium of exchange, unit of account. Bitcoin is doing the first job now. That is the product. People and firms volunteer to hold a bearer claim that cannot be diluted by the same process that expands M2.</p>\n<p>It is not yet the yardstick. Almost no one writes rent, payroll, or a mortgage in sats. Businesses that accept bitcoin still price in fiat. Judging a store of value by unit-of-account criteria is a category error. Gold was a reserve and a settlement asset long before most prices were written in ounces. The dollar is a unit of account by law and habit. Its record as a store of value is why the second option exists.</p>\n<p>You do not need all three functions on day one. Sequencing is how money actually spreads: save first, settle where it is cheaper, denominate last.</p>\n<h4 class=\"article-subhead\">Relativity vs volatility</h4>\n<p>Quote bitcoin in dollars and bitcoin looks unstable. Quote a house, a wage, or a Treasury in bitcoin and the dollar looks unstable. Nothing in the good changed. The measuring stick did. Emerging-market currencies look chaotic for the same reason: we quote them in dollars.</p>\n<p>Two limits keep this honest. First, the switch — if it comes — is gradual. A parallel system can gain share for a long time while fiat still clears most of GDP. Second, bitcoin’s own dollar volatility has already compressed as the market matured. Deeper books and longer-duration holders can calm the series without erasing the policy mismatch. The pair stays high-beta because one stock is a rule and the other is a choice made in treasuries and banks.</p>\n<h4 class=\"article-subhead\">A parallel system, not a failed dollar</h4>\n<p>Bitcoin is not a broken version of the existing financial system. It is a parallel one. It has its own currency, its own monetary policy, and its own settlement: final transfer of a bearer claim, without a commercial bank or a central bank as the clearing house. Anyone can hold the reserve asset directly. Public companies that put bitcoin on the balance sheet are just the listed version of that choice.</p>\n<p>The dollar system still clears wages, taxes, most debt, and most GDP. Coexistence is the base case, not a halfway house. The BTC/USD rate is simply the floating exchange rate between the two regimes.</p>\n<p>That stack already hints at a division of labor. Bitcoin is the thing you save and settle in. An elastic token — bank deposits, T-bill funds, a regulated stablecoin — is the thing you spend. People who refuse to hoard the elastic token will turn it over quickly; high velocity in the spending stock is what you get when the savings asset sits next door. You already see the edge of this in treasury desks, remittances, and cross-border settlement: a neutral claim that does not require either side to hold the other country’s credit money.</p>\n<h4 class=\"article-subhead\">Bitcoin doesn’t solve macroeconomic problems</h4>\n<p>Bitcoin is often sold as a macroeconomic tool: the thing that will fix inflation, close the deficit, or replace the central bank. That is the wrong scale. Participation is voluntary. Nobody is drafted, and nobody adopts it by decree. A household or a firm decides whether to hold part of its savings under a rule instead of under an authority. That is a portfolio decision and a property-rights decision. It is microeconomics.</p>\n<p>It does not set the policy rate, tax, run the labor market, or manage aggregate demand. It protects the chooser.</p>\n<p>The exit option still has a macroeconomic shadow, and it should be stated carefully. If balances can leave the local unit for a bearer reserve, bad policy gets more expensive. That is capital mobility, not a forecast that fiat states vanish. The cost of debasement becomes more visible when a parallel reserve exists.</p>\n<p>Time and market share change the numeraire. They do not need to abolish the dollar first. Until they do, economists will keep measuring bitcoin in dollars and calling the measuring stick “Bitcoin’s volatility.” Inside the parallel system the policy is already stable. What gets called Bitcoin’s volatility is the dollar moving against that rule.</p>\n        <p class=\"xnote\"><a href=\"https://x.com/PaperstreetBTC\" target=\"_blank\" rel=\"noreferrer noopener\">Follow us on X at Paper Street BTC</a></p>\n        <div class=\"xpill-wrap\"><a class=\"xpill\" href=\"https://x.com/PaperstreetBTC\" target=\"_blank\" rel=\"noreferrer noopener\" aria-label=\"Follow @PaperstreetBTC on X\"><span class=\"xf-owl\" aria-hidden=\"true\"><picture><source type=\"image/webp\" srcset=\"assets/img/owl-220.webp\"><img src=\"assets/img/owl-220.png\" alt=\"\" width=\"30\" height=\"30\" loading=\"lazy\"></picture></span><span class=\"xf-ps\" aria-hidden=\"true\">Paperstreet</span><span class=\"xf-x\"><svg viewBox=\"0 0 24 24\" width=\"22\" height=\"22\" aria-hidden=\"true\" focusable=\"false\" fill=\"currentColor\"><path d=\"M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z\"/></svg></span></a></div>"
  },
  {
    "slug": "rules-based-sleeves",
    "date": "15 Sep 2026",
    "title": "Rules-based sleeves a pleb can run",
    "excerpt": "Most people do not need another analyst. They need a book they can explain in one breath, rebalance monthly, and leave alone for five years. Four sleeves. Same principles on every sleeve.",
    "xUrl": "https://x.com/i/article/2099928332255006720",
    "cover": {
      "src": "assets/articles/rules-based-sleeves.jpg",
      "alt": "Rules-based sleeves a pleb can run",
      "width": 1250,
      "height": 500,
      "webpSrcset": "assets/img/rules-based-sleeves-600.webp 600w, assets/img/rules-based-sleeves-1250.webp 1250w",
      "sizes": "(max-width: 640px) 100vw, 640px"
    },
    "bodyHtml": "<p>Rules-based sleeves a pleb can run. No timing. No options. Dividend cash goes back into the stack on the day it hits.</p>\n<p>This is not financial advice.</p>\n<p>Most people do not need another analyst. They need a book they can explain in one breath, rebalance monthly, and leave alone for five years.</p>\n<p>Paperstreet is four of those books. Same principles on every sleeve: simplicity, scale for a normal account, a five-year clock, Buffett/Munger temperament, and DCA so nobody has to pretend they can time Bitcoin.</p>\n<p>The hurdle is spot BTC. Retail already has the easy benchmarks — BRK.B, SPY, QQQ, GLD, raw BTC, raw MSTR. Buy and hold. No rebalance. If a sleeve cannot live next to those, it does not belong in the book.</p>\n<h4 class=\"article-subhead\">The two stacking sleeves</h4>\n<p>Berkshire Killer is the balanced growth book.</p>\n<p>40% BTC / 20% STRC / 30% TSLA / 10% PLTR.</p>\n<p>Continuous BTC stacking. STRC dividend rebalanced into BTC on the day it is issued. Bitcoin is the core. Tesla and Palantir are the operating-company growth sleeve. STRC is the cash engine that buys more BTC without a timing call.</p>\n<p>Hodler Jam Sandwich is the set-and-forget stack.</p>\n<p>70% BTC / 10% STRC / 20% MSTR.</p>\n<p>Continuous BTC stacking. STRC dividend into BTC on issue day. Ditch the analyst. You do not need a fourth equity. Most of the book is coin. MSTR is the only listed lever. STRC pays the next coin.</p>\n<h4 class=\"article-subhead\">The two leverage sleeves</h4>\n<p>Hedge Fund Killer keeps the same simplicity and turns the lever up.</p>\n<p>55% BTC / 35% MSTR / 10% STRC.</p>\n<p>Continuous BTC and MSTR stacking. STRC dividend split 50/50 into BTC and MSTR on issue day. No options. Monthly maintenance so the weights do not drift into a dare. Do not get greedy.</p>\n<p>Saylor Moon is the passive high-beta degen.</p>\n<p>50% MSTR / 50% STRC.</p>\n<p>Continuous MSTR stacking. STRC dividend into MSTR on issue day. No coin in the target weights. The whole book is Saylor equity plus the preferred that funds the next share.</p>\n<h4 class=\"article-subhead\">The only rules that matter</h4>\n<p>Weights are the book. They do not get rewritten mid-year because a tape looks ugly.</p>\n<p>Dividends move on issue day, not when it feels clever. Berkshire and Hodler Jam Sandwich: STRC → BTC. Hedge Fund Killer: STRC → BTC and MSTR at 50/50. Saylor Moon: STRC → MSTR.</p>\n<p>DCA is monthly. That is the strategy. The point of the book is to stop helping people time the market.</p>\n<p>Maintenance is monthly on the two leverage sleeves. That is hygiene, not a trade.</p>\n<h4 class=\"article-subhead\">The point</h4>\n<p>These sleeves exist so you can stack Bitcoin passively. Monthly DCA. Dividend cash hits and buys more of the book the same day. No trading calendar. No options. No analyst jargon.</p>\n<p>Pick one book. Fund it. Leave it on the five-year clock.</p>\n        <p class=\"xnote\"><a href=\"https://x.com/PaperstreetBTC\" target=\"_blank\" rel=\"noreferrer noopener\">Follow us on X at Paper Street BTC</a></p>\n        <div class=\"xpill-wrap\"><a class=\"xpill\" href=\"https://x.com/PaperstreetBTC\" target=\"_blank\" rel=\"noreferrer noopener\" aria-label=\"Follow @PaperstreetBTC on X\"><span class=\"xf-owl\" aria-hidden=\"true\"><picture><source type=\"image/webp\" srcset=\"assets/img/owl-220.webp\"><img src=\"assets/img/owl-220.png\" alt=\"\" width=\"30\" height=\"30\" loading=\"lazy\"></picture></span><span class=\"xf-ps\" aria-hidden=\"true\">Paperstreet</span><span class=\"xf-x\"><svg viewBox=\"0 0 24 24\" width=\"22\" height=\"22\" aria-hidden=\"true\" focusable=\"false\" fill=\"currentColor\"><path d=\"M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z\"/></svg></span></a></div>"
  },
  {
    "slug": "apocalypse-insurance",
    "date": "13 Jul 2026",
    "title": "Bitcoin’s true value isn’t apocalypse insurance",
    "excerpt": "Bitcoin’s true significance is not limited to crisis scenarios. It remains highly valuable even in a world where governments act responsibly. Absolute scarcity enforced by code, not policy.",
    "xUrl": "https://x.com/i/article/2076674744280072192",
    "cover": {
      "src": "assets/articles/apocalypse-insurance.jpg",
      "alt": "Bitcoin’s true value isn’t apocalypse insurance",
      "width": 1168,
      "height": 467,
      "webpSrcset": "assets/img/apocalypse-insurance-600.webp 600w, assets/img/apocalypse-insurance-1168.webp 1168w",
      "sizes": "(max-width: 640px) 100vw, 640px"
    },
    "bodyHtml": "<p><strong>Bitcoin’s True Value Isn’t Apocalypse Insurance — It’s Something Much More Important</strong></p>\n<p>For years, Bitcoin’s story has been dominated by an apocalyptic narrative. The idea that governments will destroy their currencies through reckless money printing, leading to fiat’s collapse, has been heavily promoted not only by traditional gold bugs, but also by many in the Austrian school of economics. In this view, Bitcoin is positioned as the money that will take over once the current system inevitably fails.</p>\n<p>This doomer framing, however, misses Bitcoin’s deeper and more lasting importance.</p>\n<p>Bitcoin’s true significance is not limited to crisis scenarios. It remains highly valuable even in a world where governments act responsibly. In fact, Bitcoin can comfortably fit within a traditional monetarist and neoclassical economic framework.</p>\n<p>Consider a stable economic environment where governments run fiscal surpluses, keep inflation low and predictable, and follow a steady monetary rule similar to Milton Friedman’s k-percent rule.</p>\n<p>In such a world, fiat would continue to serve effectively as the main medium of exchange for daily transactions. Bitcoin, by contrast, would function as a parallel monetary system — a superior store of value and long-term savings technology.</p>\n<p>Even under a disciplined fiat regime, Bitcoin offers a unique advantage that no government currency can match: <strong>absolute scarcity</strong>. While a responsible central bank may follow a monetary rule today, that rule is ultimately enforced by human institutions and can be changed tomorrow. Bitcoin’s fixed supply of 21 million coins is enforced by mathematics and decentralized consensus — it cannot be altered.</p>\n<p>This distinction between relative scarcity (managed by policy) and absolute scarcity (enforced by code) is powerful. Beyond scarcity, Bitcoin provides practical microeconomic benefits: it is borderless, censorship-resistant, seizure-resistant, perfectly divisible, and instantly verifiable. These features reduce transaction costs and strengthen property rights, concepts well-understood in neoclassical economics.</p>\n<p>Historical examples support this view. Scotland’s free banking period and the 19th-century U.S. free banking era both saw private currencies successfully operating in parallel with official money. The Eurodollar market later demonstrated how a parallel financial system could thrive alongside traditional banking without replacing it.</p>\n<p>The healthiest outcome is not monetary collapse, but peaceful coexistence. When governments accept Bitcoin’s presence and respond by maintaining monetary discipline, citizens gain access to both a stable domestic currency for daily use and a neutral, hard asset for preserving long-term wealth.</p>\n<p>Bitcoin, understood this way, is not a radical rejection of mainstream economics. It aligns naturally with monetarist principles of rules-based money and neoclassical ideas around property rights, transaction costs, and individual choice.</p>\n<p>The strongest case for Bitcoin is not that fiat will fail. It is that Bitcoin represents better money — even when fiat is working at its best.</p>\n        <p class=\"xnote\"><a href=\"https://x.com/PaperstreetBTC\" target=\"_blank\" rel=\"noreferrer noopener\">Follow us on X at Paper Street BTC</a></p>\n        <div class=\"xpill-wrap\"><a class=\"xpill\" href=\"https://x.com/PaperstreetBTC\" target=\"_blank\" rel=\"noreferrer noopener\" aria-label=\"Follow @PaperstreetBTC on X\"><span class=\"xf-owl\" aria-hidden=\"true\"><picture><source type=\"image/webp\" srcset=\"assets/img/owl-220.webp\"><img src=\"assets/img/owl-220.png\" alt=\"\" width=\"30\" height=\"30\" loading=\"lazy\"></picture></span><span class=\"xf-ps\" aria-hidden=\"true\">Paperstreet</span><span class=\"xf-x\"><svg viewBox=\"0 0 24 24\" width=\"22\" height=\"22\" aria-hidden=\"true\" focusable=\"false\" fill=\"currentColor\"><path d=\"M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z\"/></svg></span></a></div>"
  }
];
  var list = document.getElementById('articlesList');
  if (!list) return;

  function validArticle(a) {
    return !!a && typeof a.slug === 'string' && a.slug &&
      typeof a.date === 'string' && a.date &&
      typeof a.title === 'string' && a.title &&
      typeof a.excerpt === 'string' && a.excerpt &&
      typeof a.xUrl === 'string' && /^https:\/\/x\.com\//.test(a.xUrl) &&
      typeof a.bodyHtml === 'string' && a.bodyHtml &&
      !!a.cover && typeof a.cover.src === 'string' && a.cover.src &&
      typeof a.cover.alt === 'string';
  }
  function validManifest(j) {
    if (!j || !Array.isArray(j.articles) || !j.articles.length) return null;
    var seen = {};
    for (var i = 0; i < j.articles.length; i++) {
      var a = j.articles[i];
      if (!validArticle(a) || seen[a.slug]) return null;
      seen[a.slug] = 1;
    }
    return j.articles;
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function card(a) {
    var art = el('article', 'article');
    art.setAttribute('data-slug', a.slug);
    var pic = el('picture');
    if (a.cover.webpSrcset) {
      var source = el('source');
      source.type = 'image/webp';
      source.srcset = a.cover.webpSrcset;
      if (a.cover.sizes) source.sizes = a.cover.sizes;
      pic.appendChild(source);
    }
    var img = el('img', 'article-cover');
    img.src = a.cover.src;
    img.alt = a.cover.alt;
    if (a.cover.width) img.width = a.cover.width;
    if (a.cover.height) img.height = a.cover.height;
    img.loading = 'lazy';
    pic.appendChild(img);
    art.appendChild(pic);
    art.appendChild(el('p', 'article-date', a.date));
    art.appendChild(el('h3', null, a.title));
    var ex = el('div', 'article-excerpt');
    ex.appendChild(el('p', null, a.excerpt));
    art.appendChild(ex);
    var full = el('div', 'article-full');
    full.hidden = true;
    full.innerHTML = a.bodyHtml; /* trusted site content from our own manifest */
    art.appendChild(full);
    var actions = el('div', 'article-actions');
    actions.appendChild(el('button', 'read-toggle', 'Read on website'));
    var link = el('a', 'article-link', 'Read on X \u2192');
    link.href = a.xUrl;
    link.target = '_blank';
    link.rel = 'noreferrer noopener';
    actions.appendChild(link);
    art.appendChild(actions);
    return art;
  }
  function render(articles, source) {
    list.textContent = '';
    articles.forEach(function (a) { list.appendChild(card(a)); });
    list.setAttribute('data-articles-source', source);
  }

  var settled = false;
  function useFallback() {
    if (settled) return;
    settled = true;
    render(FALLBACK, 'fallback');
  }
  var timer = null, ctrl = null;
  try {
    ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    if (ctrl) timer = setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, 8000);
    fetch('assets/articles.json', { cache: 'no-cache', signal: ctrl ? ctrl.signal : undefined })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (j) {
        var articles = validManifest(j);
        if (!articles) throw new Error('invalid manifest');
        if (timer) clearTimeout(timer);
        if (settled) return;
        settled = true;
        render(articles, 'manifest');
      })
      .catch(function () { if (timer) clearTimeout(timer); useFallback(); });
  } catch (e) { useFallback(); }

  /* Read-on-website modal (preserved from the old s1.js, delegated). */
  list.addEventListener('click', function (ev) {
    var btn = ev.target.closest ? ev.target.closest('.read-toggle') : null;
    if (!btn) return;
    var article = btn.closest('.article');
    if (!article) return;
    var title = article.querySelector('h3').textContent;
    var date = article.querySelector('.article-date').textContent;
    var fullHtml = article.querySelector('.article-full').innerHTML;
    var coverEl = article.querySelector('.article-cover');

    var modal = el('div', 'article-modal article-modal--x');
    if (coverEl) {
      var fig = el('figure', 'modal-cover');
      var cimg = el('img');
      cimg.src = coverEl.getAttribute('src');
      cimg.alt = coverEl.alt;
      fig.appendChild(cimg);
      modal.appendChild(fig);
    }
    var hero = el('div', 'modal-hero');
    var brand = el('div', 'modal-brand');
    var pic = el('picture');
    var source = el('source');
    source.type = 'image/webp';
    source.srcset = 'assets/img/owl-220.webp';
    pic.appendChild(source);
    var logo = el('img', 'modal-logo');
    logo.src = 'assets/img/owl-220.png';
    logo.alt = '';
    pic.appendChild(logo);
    brand.appendChild(pic);
    var head = el('div');
    head.appendChild(el('p', 'modal-date', date));
    head.appendChild(el('h2', null, title));
    brand.appendChild(head);
    hero.appendChild(brand);
    var actions = el('div', 'modal-actions');
    var pdf = el('a', 'download-pdf', 'Download PDF');
    pdf.href = 'assets/pdf/' + title.replace(/[^a-z0-9]/gi, '_').toLowerCase() + '.pdf';
    pdf.setAttribute('download', '');
    pdf.target = '_blank';
    pdf.rel = 'noreferrer noopener';
    actions.appendChild(pdf);
    actions.appendChild(el('button', 'close-modal', 'Close'));
    hero.appendChild(actions);
    modal.appendChild(hero);
    var body = el('div', 'modal-body');
    body.innerHTML = fullHtml;
    modal.appendChild(body);
    document.body.appendChild(modal);
    document.body.style.overflow = 'hidden';
    modal.querySelector('.close-modal').addEventListener('click', function () {
      modal.remove();
      document.body.style.overflow = '';
    });
  });

  window.PSArticles = { fallback: FALLBACK, validManifest: validManifest };
})();
