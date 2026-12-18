# Price Watch Home Assistant App

## Účtenky z e-mailu

V **Moje nákupy → Účtenky z e-mailu** můžete otevřít soubor EML i bez připojené schránky. Zkontrolujte položky, přiřazení a částku a zvolte **Potvrdit a zapsat nákup**. Uložení aktualizuje rozpočet i inventář. Přeskočením návrhu se pošta nemění.

### Volitelné automatické čtení

Ve výchozím stavu je vypnuté. Vytvořte ve schránce vyhrazenou složku nebo štítek `PriceWatch` a směrujte do ní pouze účtenky. V nastavení doplňku Home Assistantu vyplňte následující volby a restartujte doplněk.

- `receipt_imap_host` – server IMAP s TLS na portu 993, výchozí `imap.gmail.com`.
- `receipt_imap_user` – přihlašovací jméno. Ponecháním nevyplněné volby automatické čtení vypnete.
- `receipt_imap_secret` – heslo aplikace pro IMAP. Použijte poskytovatele podporujícího přihlášení heslem přes TLS. OAuth není podporován.
- `receipt_imap_folder` – výchozí `PriceWatch`. Název smí obsahovat písmena bez diakritiky, číslice, tečku, pomlčku nebo podtržítko. INBOX není povolen.

Aplikace kontroluje pouze tuto složku po cyklu katalogu. Z posledních 30 dnů projde nejvýše 5 000 nejnovějších zpráv, v jednom cyklu načte až tři nové. Používá režim pouze pro čtení a nemění příznaky zpráv. Zpracuje zprávy do 5 MiB. Přednost mají textová PDF (až 5 příloh do 3,6 MB, prvních 5 stran), poté prostý text nebo HTML s desetinnými částkami. Obrázkové doklady otevřete ve skeneru. Odkazy ani externí obrázky nestahuje.

Nezpracované návrhy uchovávají místně až 30 000 znaků textu na doklad a jsou viditelné uživatelům s přístupem k doplňku. Při více než 15 čekajících návrzích uvolněte místo potvrzením nebo přeskočením. Zprávy ani přílohy se do evidence neukládají. Přihlašovací údaje nejsou součástí migračního ZIPu Price Watch. Stav kontroly ukazuje i atribut `receipt_mail` senzoru diagnostiky.

## Domácí inventář, záruky a finance

V části **Moje nákupy → Domácí inventář a záruky** vyhledejte výrobek nebo model. U rozpoznaného nářadí, nabíječek a baterií se použijí i dřívější nákupy. Volba **I ostatní nákupy** umožní přidat další položky. Po rozbalení řádku upravte zařazení, kategorii, obchod, systém a datum konce záruky podle dokladu. V Home Assistantu se zobrazí trvalé oznámení v posledních 30 dnech záruky. Storno nákupu odstraní i jeho záznam z inventáře.

Hodnota inventáře je součet zaplacených částek. Ručně zadané vybavení z dílny má u stejného výrobku přednost při kontrole počtu kusů. U X12V Team a X20V Team potvrďte nejisté modely podle štítku. Samotné napětí nestačí. Doporučené příslušenství zahrnuje dostupné baterie a nabíječky známé řady s uvedenou slevou alespoň 15 % a kontrolou do 24 hodin.

Skener čte také prvních pět stran textového PDF do 3,6 MB. U obrázkového PDF použijte snímek. Slevu pod položkou odečítá z tohoto řádku, kupón rozdělí mezi dosavadní položky podle ceny. Zkontrolujte rozdělení a celkovou částku. U váženého zboží (např. 0,500 kg x 20,00) ukládá hmotnost v kg a cenu bez srovnání s kusovou cenou. V evidenci zůstává původní název položky i oprava pro další účtenky stejného obchodu.

V **Měsíčním přehledu** najdete výdaje podle obchodu a kategorie i vývoj úspor za šest měsíců. Při zapnutém denním HTML přehledu se první den měsíce od 8 hodin pražského času odesílá na stejný cíl přehled za uzavřený měsíc. Při nejistém převzetí se e-mail automaticky neopakuje.

Po každém cyklu se obnoví stavy Home Assistantu s předponou `sensor.price_watch_` a názvy `monthly_spend`, `monthly_savings`, `inventory_value`, `expiring_warranties`, `accessory_deals` a `budget_remaining`. Bez rozpočtu nebo srovnatelných nákupů je příslušná hodnota `unknown`.

## Skenování účtenek

V části **Moje nákupy → Naskenovat účtenku** vyfoťte českou účtenku, vyberte obrázek nebo vložte text. Rozpoznání probíhá přímo v doplňku. Fotografie ani celý text účtenky se do evidence neukládají.

Zkontrolujte obchod, datum, položky, přiřazení výrobků a celkovou částku v Kč. Po shodě součtu s účtenkou zvolte **Potvrdit a zapsat nákup**. Aplikace zapíše všechny položky najednou a odebere zakoupené výrobky ze seznamu. Nepřiřazené položky se započítají do výdajů bez odhadu úspory.

Při opakovaném importu aplikace kontroluje duplicity. Pro dva shodné nákupy ve stejném obchodě a dni vyplňte rozdílná čísla účtenek.

## Ověření značky při výběru produktů

Při automatickém načítání mapy Lidlu vybírá Price Watch adresy, ve kterých je prvním slovem názvu za `/p/` značka Parkside. Pravidlo platí i pro dříve nalezené adresy s motivem Parkside a jejich čekající kontroly. Historie cen zůstává zachována.

Při čtení stránky se samostatně ověří značka produktu. Pokud stránka uvádí jinou značku, diagnostika ji eviduje jako **Vynecháno kvůli značce** a vynechá rychlé opakování. Chybějící údaje a chyby spojení se nadále kontrolují opakovaně.

## Přímé odkazy do Price Watch

Pro denní a týdenní přehled i cenová upozornění lze nastavit `dashboard_url`. Otevřete v Home Assistantu aplikaci Price Watch přes **Otevřít webové rozhraní** a zkopírujte adresu ve tvaru `https://ha.example.org:8123/app/01ee3f4f_price_watch`. Po uložení nastavení restartujte aplikaci. Odkaz stále vyžaduje přihlášení do Home Assistantu.

Použijte adresu dostupnou příjemcům. Adresy s přístupovým tokenem, parametry nebo cestou `/api/hassio_ingress/` se nepřijímají. Bez nastavené adresy zůstává výchozí přesměrování My Home Assistant. Dříve odeslané zprávy se nezmění.

## Chytrý nákupní poradce

- **Kdy nakoupit** v detailu produktu ukazuje odhad ceny za 7, 14 a 30 dní, četnost poklesů během období a orientační jistotu. Základem je medián poměrů koncové a počáteční ceny ve stejně dlouhých nepřekrývajících se obdobích za poslední rok. Pro odhad jsou nutná čtyři období s alespoň 85 % dní a oběma krajními cenami. Pro návrh čekání je nutných osm období. Odhad nezaručuje budoucí cenu.
- **Asistent → Doprava** umožňuje zadat sazby a hranice pro dopravu zdarma. Jeden výrobek se všemi kusy se nakupuje v jednom obchodě. U cen s dopravou zkoušíme všechna rozdělení do 65 536 kombinací. Nad tuto hranici porovnáme variantu nejlevnějších položek a varianty s předností jednotlivých obchodů. Rozpočtový výběr zachovává přednost cílových cen.
- **Příležitosti** u oblíbených výrobků a cenových cílů využijí i výrazný pokles proti obvyklé ceně bez slevové cenovky. Platí nastavený práh mimořádné slevy a výborné hodnocení. Opakované samostatné upozornění na rekord během týdne vyžaduje další pokles alespoň o 3 %. Detail upozorní na rozdíl mezi deklarovanou a pozorovanou slevou alespoň o 10 procentních bodů.
- **Moje dílna** je v Asistentovi. Přes detail výrobku můžete potvrdit systém X12V Team nebo X20V Team, případně uložit vlastní nářadí, nabíječky a baterie. U nářadí bez baterie se odhad kompletu řídí systémem, výbavou a dostupnými nabídkami. Ověřte kompatibilitu podle návodu. Příslušenství se do košíku samo nepřidává.
- **Moje nákupy → Centrum úspor** ukazuje měsíc a příslušný rok, výdaje, úsporu oproti obvyklým cenám a nákup s největší úsporou. Potenciální úspora z porovnání obchodů zůstává oddělená od nákupů s účtenkou.

Nastavení dopravy a výbavy je společné pro instalaci a ukládá se lokálně.

## Osobní nákupní asistent

V záložce **Asistent** přidejte výrobek z tipů nebo katalogu. V **Moje nákupy** nastavte množství a případně měsíční rozpočet. Po návratu uvidíte doporučený nákup, rozdíl proti Lidlu a zůstatek po nákupu.

- **Koupit** má přednost při splnění cílové ceny, potom u výrobků bez cíle od 75 bodů podle historie Lidlu.
- **Počkat** znamená cenu nad cílem nebo nižší skóre. **Odložit** ukazuje, kolik v rozpočtu chybí na celé množství. **Ověřit** označuje chybějící nebo nespolehlivé podklady.
- Do odhadu vstupují dostupné ceny Lidlu do jedné hodiny a ověřené externí ceny do šesti hodin. Cíl za kus nezahrnuje dopravné. Původní upozornění zůstávají vázaná na Lidl.
- Přes název otevřete detail a alternativy. Skutečnou částku podle účtenky potvrďte přes **Zakoupeno**. Asistent nic neobjednává. Po delší době použijte **Obnovit**.

Plán je společný pro uživatele téže instalace. Bez historie nákupů jsou k dispozici obecné tipy.

## Pro vás ve verzi 2.9

Záložka **Pro vás** nabízí až deset výrobků skladem. Bez rozpoznaného
zájmu se ukáže označený obecný výběr podle slev. V části **Moje nákupy**
zaznamenejte skutečný nákup. Samotné přidání do seznamu se nepočítá.

Price Watch vychází z názvů výrobků na účtenkách za posledních 180 dní
včetně dneška. Nákupy staré 0 až 29 dní mají váhu tři, 30 až 89 dní
váhu dvě a ostatní váhu jedna. Každý řádek se započítá jednou bez ohledu
na počet kusů. Přednost mají opakované zájmy a související příslušenství.
Při shodě rozhoduje sleva a poté nižší cena. U každého tipu uvidíte důvod.
Před nákupem ověřte rozměry a kompatibilitu v obchodě.

Výběr vynechá skryté a rozbalené zboží, starší měření, nedostupné položky,
již zakoupené výrobky a rozpoznané stejné modely. Respektuje nastavené
kategorie a zbývající měsíční rozpočet v Kč. Posuzuje cenu jednoho kusu
každého výrobku zvlášť. Pokud nic nevyhovuje, může zůstat prázdný.

Výpočet probíhá v doplňku nad společnou evidencí nákupů této instalace.
Po zrušení nákupu se tipy přepočítají. Při shodě přibude v týdenním
e-mailu sekce **Pro vás podle nákupů**. Denní přehled, cenová upozornění
a skóre výhodnosti se nemění.

## Porovnání čtyř obchodů

K Lidl.cz a Hometrio přibyly [Říše snů](https://www.risesnu.cz/znacka/parkside/) a [Nejlevnější Zboží](https://www.nejlevnejsizbozi.cz/znacka/parkside/).

V **Nabídky → Porovnání obchodů** vyberte obchod nebo zaškrtněte **Levnější než Lidl bez dopravy**. Detail ukazuje všechny nalezené shody, ceny s DPH, čas kontroly, sklad a odkazy. Do plánu vstupují jen dostupné a ověřené shody bez zjištěného rozdílu ve výbavě.

V **Asistent → Doprava** lze přidat sazby nových obchodů a hranice pro dopravu zdarma. Při zapnuté dopravě se nové obchody bez zadané sazby vynechají. Nula znamená dopravu zdarma. Bez zapnuté dopravy se porovnávají ceny zboží ze všech obchodů.

Kontroly obchodů probíhají nezávisle. Po chybě se načtení opakuje za hodinu. Starší nabídky se do plánu nezapočítají a po 24 hodinách se skryjí.

Každých šest hodin kontrolujeme dvě stránky kategorie nářadí Hometrio a první stránku značky Parkside obou nových obchodů. Výsledky ukládáme zvlášť do souborů `/data/shop-prices.json`, `/data/shop-risesnu.json` a `/data/shop-nejlevnejsizbozi.json`. Externí ceny neovlivní historii ani upozornění Lidlu.

## Podobné produkty a alternativy v2.7

Záložka **Levnější alternativy** ukazuje výrobky skladem, pro které existuje
levnější nabídka stejného typu. Tlačítko na kartě otevře porovnání. V detailu
lze přejít na jiný výrobek a vrátit se k předchozímu porovnání.

Price Watch vybere až pět dostupných položek ze stejného katalogu a ve
stejné měně. Kontroly obou stran musejí být nejvýše 24 hodin staré. Skryté
nabídky se nezobrazí. Také u vyprodaného výrobku lze najít náhradu skladem,
ale bez výpočtu rozdílu proti nedostupné ceně.

Porovnání vychází z českých názvů, typu výrobku, pohonu, napětí a informací
o balení. Zjevně rozdílná napětí vyřadíme. Při rozdílech nebo nejasnostech
v rozpoznaných parametrech uvidíte označení **Podobný výrobek** a důvod.
Přednost mají bližší shody a nižší cena. Rozdíl cen nezahrnuje dopravu.
Shoda názvu nezaručuje stejný výkon ani kompatibilitu příslušenství.
Před nákupem ověřte konkrétní model a dodávanou výbavu v obchodě.

Porovnání běží místně, bez dalších dotazů na obchod. Historie, osobní
nastavení a upozornění zůstávají oddělené pro každý výrobek.

## Novinky a připravované akce v2.6

**Novinky** ukazují produkty poprvé nalezené v katalogu během posledních
sedmi dní. Prvotní import se nepočítá. Přejmenování ani změna varianty
známé stránky nezakládají novinku. Detail se objeví po načtení produktu.

**Chystá se** zobrazuje budoucí termíny v prodejnách, které Lidl zveřejnil
u jednotlivých výrobků Parkside. Hledat můžete podle názvu výrobku i akce.
Cenu e-shopu ukážeme zvlášť, jen když má stejný den zahájení a je jednotná
pro všechny varianty. Dostupnost v konkrétní prodejně tím není zaručena.
Oznámení nezmění historii cen ani nespustí cenové upozornění.

Price Watch kontroluje až deset kampaní s termínem v příštích 31 dnech
z české úvodní stránky Lidlu každých šest hodin. Přednost mají dílna,
garáž a Parkside. Při chybě zkusí kontrolu za hodinu a nejvýše 24 hodin
ukazuje dříve získané údaje. Začínající akce zmizí z výhledu v den zahájení.

**Týdenní HTML e-mail** nyní obsahuje fotografie produktů a podle dostupnosti
také obě nové sekce, každou s nejvýše deseti položkami. Fotografie se načítají
přes HTTPS. Při blokování obrázků zůstane čitelný název a odkaz na produkt.

## Nákupní asistent v2.5

Na kartě produktu zapněte **Naskladnění** nebo **Minimum**. U oblíbených
produktů jsou obě volby zapnuté automaticky, dokud je jednotlivě nezměníte.
Obnovení výchozích voleb odstraní i tyto změny. Skryté produkty neupozorňují.
S aktivními chytrými upozorněními dostanete e-mail a na nastavená zařízení
také mobilní zprávu po zjištění změny. Souběžné důvody spojujeme do jedné
zprávy. Čas výpadku odhadujeme od prvního pozorování nedostupnosti.
Rekord vyžaduje cenu přísně pod všemi dříve pozorovanými dostupnými cenami
stejné varianty a měny a nejméně sedm předchozích dní s cenou.

V **Graf, odhad a cíl** porovnáváme cenu s mediánem posledních dostupných
cen jednotlivých dní za 30, 60 a 90 dní před měřením. Pro každé období
vyžadujeme nejméně sedm dní s cenou. Slevu z cenovky počítáme jen z ověřené
přeškrtnuté ceny v hlavní nabídce Lidlu v Kč. Starší měření tento údaj
nemají. Pokud sleva z cenovky překonává úsporu proti 90dennímu mediánu
alespoň o 10 procentních bodů, zobrazí se upozornění. Rozdíl sám o sobě
nedokazuje klamání zákazníků.

Při zapnutém denním HTML přehledu přijde každou neděli v prvním cyklu
od 8.00 pražského času také **týdenní nákupní přehled** na stejnou adresu.
Zahrnuje aktuální nabídky v Kč ověřené během 24 hodin, srovnání s první
dostupnou cenou týdne, nové rekordy, návraty a oblíbené položky. Doporučení
koupit vyžaduje úsporu alespoň 15 % proti 90dennímu mediánu. Skutečné
úspory počítáme jen ze zadaných nákupů s uloženou srovnávací cenou za
posledních sedm kalendářních dní. Nejistá odeslání automaticky neopakujeme.

Při prvním cyklu a poté každých sedm dní vytvoří Price Watch v adresáři
`/data/automatic-care` ověřenou kopii databáze `catalog.sqlite3` a komprimovaný
archiv pozorování starších než 90 dní `history.jsonl.gz`. Každý soubor
nahrazuje pouze svou předchozí automatickou kopii. Následuje optimalizace
SQLite. Živá historie zůstává úplná a databáze může dále růst. Při méně
než trojnásobku velikosti databáze plus 128 MiB volného místa se údržba
odloží. Velikost, změnu od poslední údržby a stav najdete v **Diagnostice**.
Kopie v úložišti aplikace nechrání před ztrátou celého zařízení.

## Diagnostika a automatická obnova v2.4

V dashboardu otevřete **Diagnostika**. Zobrazí posledních 12 cyklů včetně
kontrol před denním přehledem. Vedle síťových chyb rozlišuje nečitelná
data a odstraněné stránky. Senzor `sensor.price_watch_diagnostics` poskytuje
souhrnný stav `ok` nebo `warning` a počty v atributech.

- Po neúspěšné kontrole dostane nabídka dvě šance na přednostní kontrolu,
  nejdříve po 5 a poté po 20 minutách. Při běžné dávce 25 produktů se pro
  obnovu použije až pět přednostních míst. Standardní kontroly a cílové ceny
  fungují dál. Po vyčerpání pokusů zůstane produkt v běžném pořadí.
  Stránky s chybou 404 nebo 410 mají vlastní delší intervaly.
- Pokud načtení katalogu selže nebo počet položek klesne alespoň o 30 %
  proti poslednímu běžnému stavu, aplikace zkusí načíst katalog znovu po
  15 minutách a při trvajícím problému po hodině. Neobvyklý pokles nebo
  podezření na změnu webu zobrazí místní upozornění v Home Assistantu.
  Podezření vzniká při nejméně třech nečitelných stránkách tvořících
  alespoň čtvrtinu kontrol v cyklu.
- U nabídek starších než 24 hodin lze otevřít detail ceny. Zvlášť vidíte
  chybějící odkazy na fotografie a obrázky, které se při procházení nabídek
  nepodařilo načíst v tomto prohlížeči.
- Stav denního přehledu rozlišuje přijetí službou Home Assistantu, čekání
  a nejistý výsledek. Doručení do schránky aplikace neověřuje. Nejistá
  odeslání automaticky neopakuje.
- Fronta a historie jsou v `/data/diagnostics.json`. Před přechodem ze
  staršího schématu SQLite se vytvoří ověřená kopie v `/data/migration-backups`.
  Bez úspěšné zálohy se migrace nespustí. Aktuální schéma 9 se nemění.
  Obnova z kopie zůstává ruční, aby nedošlo k přepsání nových záznamů.

## Předpověď cen a sezónnost v2.3

V dashboardu vyberte **Graf, odhad a cíl**. Stejný odhad minima se při
dostatku dat objeví i v HTML e-mailu. Výhled nezmění bodové hodnocení,
odesílání upozornění ani rozpočet. Aplikace vše počítá lokálně.

- **Minimum do 7 dní** zahrnuje dnešní cenu a dalších sedm dní. Z posledních
  12 týdenních úseků vezmeme medián poměrů minima k výchozí ceně a použijeme
  ho na dnešní cenu. Potřebujeme nejméně čtyři celé úseky, deset měření
  v různých dnech za posledních 14 dní a kladnou cenu dostupného výrobku
  ověřenou v poslední hodině. Neúplné úseky vynecháváme.
- **Jistota** je orientační. Střední znamená aspoň osm úplných úseků
  a rozpětí poměrů nejvýše 15 procentních bodů. Jinak je nízká. Ojedinělé
  slevy medián nemusí zachytit, proto ukazujeme i četnost a velikost poklesů.
- **Akce** začíná poklesem o alespoň 10 % mezi sousedními dny. Končí návratem
  nad 90 % výchozí ceny. Mezery měření přeruší sledování. Typické trvání
  a minimum vycházejí alespoň ze dvou dokončených akcí za posledních 180 dní.
  Období dalšího zlevnění ukážeme při nejméně třech začátcích, pravidelných
  odstupech s odchylkou nejvýše čtvrtiny mediánu a dostatečném pokrytí.
  Pokud celé období začátku připadá na příští týden, odhad snížíme nejvýše
  na typické minimum akcí a jistotu označíme jako nízkou.
- **Sezónnost** ukazuje až 12 měsíčních mediánů s počty měření. Den v týdnu
  zvýrazníme, pokud na něj připadnou nejméně tři čtvrtiny ze čtyř nebo více
  začátků akcí. Levnější měsíc musí být aspoň 10 % pod mediánem měsíčních
  cen ve dvou různých letech. Každý takový rok vyžaduje alespoň deset měsíců
  s nejméně 15 pozorovanými dny. Kratší historie pro roční závěr nestačí.

## Mobilní upozornění v2.2

Nainstalujte Home Assistant Companion a povolte oznámení. V nastavení
Price Watch zapněte katalog a chytrá upozornění. Do seznamu
`mobile_notify_services` přidejte celý název služby telefonu ve tvaru
`notify.mobile_app_muj_telefon`. Uložte a restartujte Price Watch.
Prázdný seznam vypne mobilní zprávy. E-mail a jeho čas zůstávají stejné.

Při dosažení cíle nebo nové mimořádné slevě dostane každý zvolený telefon
jednu zprávu za produkt. Rozbalením zprávy zpřístupníte akce.

- **Koupit** otevře stránku produktu na Lidl.cz, pokud je odkaz platný.
  Objednávku i záznam do evidence nákupů potvrzujete sami.
- **Sledovat** přidá produkt do oblíbených. Cílovou cenu si můžete zvolit
  na dashboardu.
- **Skrýt** skryje produkt v přehledech a vypne jeho cenová upozornění.
  Na dashboardu ho lze obnovit v záložce Skryté.

Sledovat a Skrýt mění společné preference celé instalace. Platí první
volba ze všech telefonů po dobu nejvýše 24 hodin, případně do dalšího
upozornění na stejný produkt. Změnu ověříte tlačítkem Obnovit v dashboardu.
Telefon musí mít spojení s Home Assistantem a Price Watch musí běžet.
Při výpadku se příjem událostí znovu připojí. Zmeškané akce se nepřehrávají.

Aplikace využívá [akce Home Assistant Companion](https://companion.home-assistant.io/docs/notifications/actionable-notifications/)
a [rozhraní Supervisoru](https://developers.home-assistant.io/docs/apps/communication/).
Není potřeba vlastní automatizace ani další síťový port. Odeslání do telefonu
se při nejistém výsledku neopakuje. Přijetí služby v Home Assistantu samo
o sobě nepotvrzuje zobrazení na telefonu.

## Moje nákupy ve verzi 2.1

V dashboardu použijte na kartě nabídky **+ Na seznam**. V záložce
**Moje nákupy** nastavte množství a měsíční rozpočet v Kč. Kliknutím na
název produktu otevřete graf a cílovou cenu. Seznam, rozpočty a nákupy
sdílejí všichni uživatelé s přístupem k dashboardu této instalace.

- Limit platí pro vybraný kalendářní měsíc podle pražského času. Prázdné
  pole limit zruší. Nula je platný limit. Nový měsíc začíná bez limitu.
- Součet seznamu používá poslední dostupné ceny. Doporučený výběr pro
  tento měsíc upřednostní splněné cíle a poté nabídky bez cíle od 75 bodů
  podle skóre. Vybírá celé položky včetně množství do zbývající částky.
  Vynechá skryté, nedostupné a déle než hodinu neověřené nabídky.
- Po nákupu zvolte **Zakoupeno** a potvrďte datum, počet kusů a celkovou
  částku podle účtenky. Uložením uzavřete položku seznamu. Chybný zápis
  můžete stornovat a zadat znovu. Rozpočet dovoluje zaznamenat i překročení.
- Úspora je rozdíl mezi obvyklou cenou za zadané množství a skutečnou
  platbou. Uchováváme medián dostupných denních závěrečných cen před
  nákupem v 90denním okně končícím dnem nákupu. Potřebujeme alespoň sedm
  předchozích dní s cenou a kladný medián. Bez srovnání započítáme jen
  výdaj. Záporná úspora znamená zaplacenou částku nad obvyklou cenou.
  Procento vychází z celkových úspor a obvyklých cen srovnatelných nákupů.
- Údaje zůstávají v souboru `/data/shopping.json` odděleně od katalogu.
  Při souběžné změně obnovte dashboard a ověřte stav před dalším zápisem.
  Aktualizace nemění automatická upozornění ani denní e-mail.

## Price Watch 2.0 – Co se dnes vyplatí

Dashboard nabízí světlý a tmavý režim, souhrn slev a dosažených cílů,
řazení podle skóre a TOP 10 dne. Denní HTML e-mail i chytrá upozornění
ukazují stejné doporučení a jeho důvod. Nastavení, historii i osobní
volby zachováváme bez migrace.

| Body | Doporučení |
| --- | --- |
| 90–100 | Koupit nyní |
| 75–89 | Velmi výhodná nabídka |
| 50–74 | Dobrá cena |
| 25–49 | Doporučuji počkat |
| 0–24 | Nevýhodná nabídka |

Skóre porovnává cenu s mediánem posledních dostupných cen jednotlivých
předchozích dní v okně 90 dní. Za běžnou cenu je 40 bodů. Za procento
úspory přičteme dva body (nejvýše 40), za procento navíc dva odečteme.
Při úspoře přidáme 10 za dosažení pozorovaného minima a až 10 podle
podílu předchozích dní s vyšší cenou. Zaokrouhlujeme na celé body.
Skóre hodnotí cenu, nikoli kvalitu výrobku nebo budoucí vývoj.

TOP 10 dne zobrazí až deset dostupných, neskrytých zlevněných položek
od 50 bodů. Rozhoduje skóre, při shodě poslední kontrola. Skóre vyžaduje
alespoň sedm předchozích dní s cenou, kladný medián a ověření dostupnosti
a ceny v poslední hodině při načtení. Ostatní položky najdete v katalogu.
V HTML přehledu mají nadále přednost splněné cíle a sledované produkty.

## Chytrá upozornění v1.9

V režimu katalogu zapněte `smart_alerts_enabled`, uložte nastavení a restartujte
Price Watch. Výchozí stav je vypnuto. Upozornění používají stejný cíl a volbu
`daily_digest_html` jako denní přehled. Přehled dál chodí podle plánu.

- Cílovou cenu nastavte v detailu produktu na dashboardu. Jakmile kontrola
  zjistí dostupnou nabídku za tuto cenu nebo levněji ve stejné měně, odešle
  aplikace zprávu. Platí to i pro nově nastavený, už splněný cíl.
- Mimořádná sleva vyžaduje pokles ceny proti minulé kontrole, slevu alespoň
  40 % proti původní ceně a hodnocení „Výborná“ podle historie. Hranici lze
  změnit pomocí `exceptional_discount_percent` (1 až 100). Skryté nabídky
  upozornění neposílají. U běžných nabídek platí i filtr kategorií.
- Zpráva odchází po úspěšné kontrole dávky. V dávce 25 položek má až pět
  produktů s cílem přednost. Interval kontroly katalogu proto nezaručuje
  kontrolu každého produktu v každém cyklu.
- Když nastanou obě podmínky současně, přijde jedna zpráva. Stejný cíl se
  znovu aktivuje po zdražení nad limit a sleva po poklesu slevy pod hranici.
  Stav v `/data/smart-alerts.json` přežije restart. Po jasném odmítnutí
  se odeslání zopakuje při další vyhovující kontrole. Při nejistém výsledku
  se automaticky neopakuje, aby nevznikaly duplicity.

## HTML e-mail v1.8

V konfiguraci aplikace zapněte **HTML denní přehled** (`daily_digest_html: true`),
uložte a restartujte Price Watch. Volba vyžaduje entitu integrace SMTP podporující
akci `smtp.send_message` s polem `html`. Pro jiné služby ponechte výchozí hodnotu
`false`. Nastavení se týká jen denního přehledu. Čas a adresáty řídí stávající
konfigurace. Při změně služby vždy ověřte, že nová entita patří k SMTP.

V jedné zprávě je úplná textová verze a HTML výběr nejvýše 15 karet. Přednost
mají dosažené cíle, ostatní hlídané položky a nové slevy. Uvnitř skupin se
zachovává řazení podle výhodnosti. Při dlouhých odkazech se může vejít méně
karet. Celkový počet odpovídá původnímu výběru. Fotografie načítá e-mailový
klient přes HTTPS a může je blokovat. Název, cena, hodnocení a odkazy zůstanou
čitelné. Barevné štítky hodnotí dostupnou historii, procentní sleva vychází
z referenční ceny. Neověřená cena se neoznačí jako dosažený cíl.

Odkazy na dashboard používají My Home Assistant a identifikátor instalace
`01ee3f4f_price_watch` z repozitáře Price Watch. Při prvním otevření může být
potřeba vybrat adresu Home Assistantu a přihlásit se. Odkaz neobsahuje token
a neumožňuje vzdálený přístup bez připojení k vlastní instanci.

## Dashboard v1.7

V režimu katalogu otevřete Nastavení → Aplikace → Price Watch → Otevřít webové
rozhraní. V detailu aplikace můžete zapnout zobrazení v postranním panelu.
Přístup zajišťuje Home Assistant Ingress. Aplikace nezveřejňuje síťový port.
V režimu pevných URL běží původní sledování bez webového katalogu.

Od verze 2.0 vybírá TOP 10 produkty podle skóre výhodnosti.
Pokles za 24 hodin porovnává první a poslední dostupnou cenu ve stejné
měně v posledních 24 hodinách. Čas posledního pozorování je na kartě.
Tlačítko Obnovit načte uložené údaje bez nového stahování z obchodu.
Filtry platí pro aktuální zobrazení. Graf ukazuje poslední dostupnou cenu
v každém pozorovaném dni podle pražského času. Posuvníkem vyberete den.
Obrázky načítá prohlížeč přes HTTPS ze zdroje uvedeného u nabídky.

Srdce, Skrýt, Vrátit a cílová cena platí pro celou instalaci i příští denní
přehled bez restartu. Cíl má měnu produktu. V detailu lze zrušit cíl nebo
obnovit všechny volby produktu z konfigurace v1.6. Jednotlivé upravené volby
mají před konfigurací přednost. Jsou uloženy v /data/dashboard-watch.json
podle identity produktu. Zálohujte celou aplikaci, samotný export katalogu
tento soubor nezahrnuje. Změny již odeslaný e-mail neopakují.

Ingress routes are relative to the app root. GET / serves the dashboard,
GET /catalog returns items and asOf, GET /history/<UUID> returns daily points
and price context. POST /edit accepts a JSON object with id, field and value
and requires X-Price-Watch set to 1. Supported fields are favorite, hidden,
target (decimal string or null) and reset (true). The UI uses these routes
through Supervisor only. No Supervisor credential is exposed to the browser.

## Catalog mode

New installations enable `catalog_enabled`. Price Watch reads only the
robots-advertised Lidl Czech Republic product sitemap, discovers Parkside and
Parkside Performance candidates and refreshes one bounded product batch per
cycle.

`catalog_batch_size` controls the maximum number of product pages in one cycle.
Never-refreshed products are selected first; later selection starts with the
oldest recorded refresh attempt. This order is durable across App restarts.
The first cycle performs sitemap discovery. Later discovery occurs every
`catalog_discovery_interval_cycles` cycles.

Catalog mode includes tools, garden equipment, batteries, chargers,
accessories and spare parts whose canonical Lidl URL is a Parkside candidate.
The product page remains authoritative for the actual brand and product data.

## Explicit mode

Existing installations without `catalog_enabled` continue to monitor their
configured `product_urls`. To select explicit mode intentionally, set
`catalog_enabled` to false and provide one or more Lidl Czech Republic Parkside
product page URLs. Catalog-only batch options are not used in this mode.

## Notifications and scheduling

The default notification entity is
`notify.gmail_parkside_kobrle_fomei_com`, matching the existing SMTP
integration. Change it if Home Assistant exposes another notify entity.

`interval_seconds` controls the fixed delay after every completed cycle. The
first cycle starts immediately. `price_drop_percentage` and
`price_drop_amount` remain optional exact decimal strings. Catalog mode
defaults to 20 percent and requires the product to be available. It prefers a
provider original price and otherwise compares with the highest prior price in
the same currency. The same product, rule type, currency and current price is
reserved durably and does not produce another email.

In catalog mode, `daily_digest_enabled` optionally sends one summary per
Europe/Prague calendar date. `daily_digest_time` uses exact 24-hour `HH:MM`
local time and defaults to `08:00`. The first completed cycle at or after that
time sends the digest. Later cycles and App restarts on the same date do not
repeat it. The digest uses `price_drop_percentage`, includes only available
products with an approved reference price, and sends an explicit empty summary
when none qualify.

From version 1.2.0, preparation rechecks up to 200 qualifying products whose
observations are older than one hour or future-dated, oldest first. Requests
reuse the existing synchronization and history processing, in serial batches
of at most 25 and without individual alerts. The final digest reloads the
results, excluding products now sold out or below the discount threshold.

Each product shows its last successful observation time (ISO with timezone
offset) and `OVĚŘENO V POSLEDNÍ HODINĚ` or
`NEOVĚŘENO V POSLEDNÍ HODINĚ`. The header counts both groups and states the
assessment timestamp. Times refer to observation-cycle starts, not exact HTTP
response or delivery times. Unsuccessful or budget-excluded checks retain
previous offers with an explicit warning; prices and availability can change
after any check. Preparation errors enter operational/weekly diagnostics and
logs as `digest refresh error`; the cycle summary includes
`digest_refresh_errors` when nonzero.

No additional settings are required. Extra requests can delay the morning
email and the next monitoring cycle. Catalog dashboard aggregates incorporate
these extra observations on the following ordinary cycle. As before, a hard
process crash after date reservation and before delivery can suppress that
day's email; the watchdog does not remove this reservation trade-off.

For a non-empty result, the single email has two possible sections:
`🆕 NOVĚ VE SLEVĚ` and `OSTATNÍ AKTUÁLNÍ SLEVY`. A product is new when it was
not present in the most recent earlier retained digest baseline. This includes
newly discovered products, known products which newly meet the threshold and
products returning after they stopped qualifying. Empty sections are omitted.
The first eligible digest after upgrading to 0.31.0 establishes the durable
baseline and intentionally marks no product as new.

The digest also reads the current yellow marketing offer from the Lidl Czech
Republic storefront home page. When present, its text and validated Lidl link
appear before the product summary. If the storefront request fails or the
published offer is malformed, Price Watch releases that date's reservation
and retries the digest on a later monitoring cycle. Product discovery,
refresh, persistence and dashboard publishing continue normally. If Lidl
publishes no offer banner, the ordinary digest is sent without that section.

`individual_notifications_enabled` controls immediate per-product price-drop
and back-in-stock messages in catalog mode. It defaults to `true` when omitted
so existing option documents remain compatible. New packaged installations
set it to `false`, leaving the daily digest as the only email. Disabling it
does not disable discovery, refresh, history, discount calculations or status
entities.

`immediate_operational_notifications_enabled` independently controls the
incident and recovery service emails. It defaults to `true` when omitted for
backward compatibility; new packaged installations set it to `false`.
`weekly_operational_summary_enabled` enables a single Czech summary for the
preceding Monday-to-Sunday period, and `weekly_operational_summary_time`
selects its Monday eligibility time in Europe/Prague (`08:00` by default).
The weekly email is omitted when the completed week contains no failed cycle.

### Product retrieval diagnostics (1.2.1)

Text HTTP errors retain the requested URL and now include a bracketed detail,
for example `[HTTP 404]`, `[HTTP 429]`, `[HTTP 503]`, `[timeout]`, `[DNS error]`,
`[TLS error]`, `[connection error]`, `[network error]`, `[decoding error]`,
`[I/O error]` or `[incomplete response after 2 attempts]`. The existing
`provider error` and `digest refresh error` log paths preserve these details.
No response bodies, headers or arbitrary network exception text are appended.
The binary catalog HTTP client and marketing-source error wrapping are unchanged.

Only an incomplete response receives the existing single retry. These labels
do not introduce retries, remove products or mark HTTP 404 as out of stock.
They do not change health classification or send additional emails. Older log
entries cannot be retrospectively classified using the new diagnostics.

Version 1.2.2 also isolates malformed HTTP status lines as
`[HTTP protocol error]`, including a remote disconnect before a status line.
The affected product fails once and remaining products continue; the raw
response line is not logged. No new retries are added and unrelated programming
errors are not suppressed. This is a text-client fix, not a change to catalog
HTTP handling, HTTP 404 lifecycle policy or DNS configuration.

Version 1.2.3 deduplicates exact URLs across digest preparation before batching.
Distinct stored product IDs sharing one URL no longer cause
`product_urls must be unique` to terminate preparation. One request refreshes
only the identity returned by the provider: other stored identities retain
their history and honest stale-data labels. No identities, histories or daily
reservations are deleted. This does not merge repeated entries in the email.

## Persistence

Catalog mode stores membership, refresh ordering, complete append-only
observations, notification reservations, daily digest reservations, daily
digest membership baselines, operational health and weekly operational
summaries in
`/data/catalog.sqlite3`.
Explicit mode stores its latest
snapshots in `/data/state.json`. Supervisor preserves both App-owned paths
across restarts and upgrades.

A valid schema-version-1 catalog database is migrated transactionally through
versions 2, 3, 4, 5, 6 and 7. Valid version-2 through version-6 databases
continue through the remaining migrations. Schema 6 adds the daily digest
membership baseline table; schema 7 adds durable weekly operational summary
buckets. Price Watch performs no automatic history deletion.

SQLite reservation and Home Assistant SMTP delivery cannot share one atomic
transaction. Ordinary reported delivery failures release the reservation for
retry. A hard process stop after reservation but before delivery can suppress
that one message; this trade-off prevents repeated email after a successful
delivery followed by a state-write failure.

## Security

The App requests Home Assistant Core API access only. Supervisor injects the
API token at runtime. The token and SMTP credentials are not App options and
are never stored by Price Watch. The App adds no ingress, exposed port or host
access.

## Stable 1.x compatibility

Version 1.0.0 changes release identity only and preserves the verified 0.31.0
runtime behavior. Existing valid App options retain their meaning and
defaults. Published entity IDs, state types and documented attribute meanings
remain compatible throughout the 1.x series. Valid SQLite schemas 1 through 7
continue to migrate sequentially to the current schema, while current schema
7 data is opened without a migration.

Human-readable notification wording may be improved in a later approved
release, but delivery count, durable reservations and retry behavior remain
stable contracts. An intentional incompatible option, entity or persistence
change requires an approved architecture decision, a migration where data is
affected and a new major version.

Version 0.27.0 additionally maps Home Assistant's shared directory writable.
Price Watch uses only `/share/price-watch-migration`, and only after an
explicit export command or a fully confirmed import configuration. It does not
scan the directory for automatic imports.

Version 0.27.1 selects the exported state from the configured monitoring mode.
An inactive state artifact left by an earlier mode transition is ignored and
is never read, exported, modified or deleted.

## Managed repository installation and migration

For a new installation, add this repository URL in the Home Assistant App
store and install Price Watch:

```text
https://github.com/rkobrle-alt/price-watch
```

Home Assistant gives a local App and a GitHub-repository App different full
slugs and different persistent `/data` directories. Adding the repository does
not convert `local_price_watch` in place. Use the following hand-off for an
existing installation.

1. Update the local App to 0.27.1 and create a Home Assistant full or partial
   backup containing `local_price_watch`.
2. In Developer Tools, call `hassio.addon_stdin` with:

   ```yaml
   addon: local_price_watch
   input: >-
     {"command":"export_migration","confirmation":"EXPORT_MIGRATION"}
   ```

3. Wait for `migration export complete` in the App log. Record the complete
   filename and SHA-256. The ZIP is in `/share/price-watch-migration`; keep an
   independent copy and inspect its `options.json`.
4. Stop, but do not uninstall, `local_price_watch`.
5. Add the repository URL above, reload the App store, install the repository
   Price Watch App and copy the exported operational settings into its
   configuration.
6. Add these three values exactly, using the filename rather than a path:

   ```yaml
   migration_import_file: price-watch-migration-YYYYMMDDTHHMMSSffffffZ.zip
   migration_import_sha256: <64 lowercase hexadecimal characters from the log>
   migration_import_confirmation: IMPORT_MIGRATION
   ```

7. Start the repository App. Import finishes before its first monitoring
   cycle. Verify an import-success log, a normal catalog cycle, the previous
   observation count in `sensor.price_watch_storage`, catalog counts and the
   next daily digest. Repeated starts with the same values are safe.
8. Remove all three `migration_import_*` settings after the successful import
   and first-cycle verification, then restart the repository App. The imported
   state remains in its `/data` directory and subsequent starts no longer
   depend on the shared migration bundle.
9. Update dashboard scripts using `hassio.addon_stdin` to the full App slug
   displayed for the repository installation. Sensor entity IDs do not
   change.
10. Keep the stopped local App and backup through an acceptance period. Remove
   them only after the managed installation is confirmed healthy.

The import refuses a path, incorrect checksum, different options, damaged
state, unexpected archive content or any unrelated existing state. It never
overwrites `options.json`. To roll back, stop the repository App and restart
the unchanged local App. Do not run both installations simultaneously because
they publish the same sensor states and may send duplicate mail.

## Operation

Start the App and inspect its log for catalog or explicit cycle summaries.
Temporary sitemap failures are reported but do not prevent refresh of already
known catalog entries. Provider page failures are isolated within the selected
batch. Persistence, rule and notification failures stop the process visibly.

After each completed cycle, the App updates `sensor.price_watch_status` and a
monetary sensor for every successfully refreshed product. Product entity IDs
use `sensor.price_watch_product_<product UUID hex>` and remain stable for the
same Lidl product.

Catalog mode also updates one aggregate `sensor.price_watch_catalog`. Its state
is `ok` when the current cycle has no catalog or provider errors and `degraded`
otherwise. Its attributes show the total retained catalog references, observed
products, currently available products, products meeting the configured
percentage discount, the exact percentage threshold, and the durable times of
the last successful discovery and refresh attempt. This single summary can be
added to a dashboard without adding every product sensor.

For a more useful dashboard overview, catalog mode also publishes:

- `sensor.price_watch_discounted_products`, whose numeric state is the number
  of currently available products meeting the configured percentage discount;
- `sensor.price_watch_catalog_errors`, whose numeric state is the current
  provider plus catalog error count;
- `sensor.price_watch_last_checked`, whose timestamp state is the latest
  completed catalog-cycle time.

The discounted-products attributes include retained, observed and available
counts together with successfully delivered and durably suppressed individual
alert counts. The established `sensor.price_watch_catalog` state remains
`ok/degraded` for backward compatibility.

## Operational health and digest diagnostics

Catalog mode publishes `sensor.price_watch_health` independently from the
backward-compatible catalog sensor. Its state is `ok`, `degraded` or `failed`.
Attributes identify the latest failure kind, consecutive failed-cycle count,
incident and recovery timestamps, notification state and App version.

One or two consecutive unhealthy cycles are `degraded`; the third is `failed`.
When immediate operational notifications are enabled, the third cycle sends
one message through the configured notify entity and one healthy cycle later
sends a recovery message after a successfully acknowledged incident alert.
Further failed cycles do not repeat that alert, and delivery failure leaves it
pending for retry. New packaged installations disable these immediate emails.

When weekly reporting is enabled, every completed cycle contributes to its
local Monday-to-Sunday bucket. From the configured time on the following
Monday, Price Watch sends one summary only if failed cycles occurred. It lists
failure cycles, incidents, recoveries, the longest failed-cycle streak, first
and last failure timestamps and counts by cause. A missed Monday run remains
eligible later in the week; reported delivery failure releases the durable
reservation for retry.

Failure diagnostics distinguish catalog discovery, provider transport,
provider data compatibility, generic total provider failure, partial provider
failure and daily-promotion retrieval. Changes between these causes do not
reset the consecutive failure count.

`sensor.price_watch_daily_digest` reports the current cycle's digest status
and retains the date, delivery time, product count and promotion flag from the
last successfully sent digest. Both sensors, operational state and weekly
summary reservations are reconstructed from SQLite after an App restart.

If percentage monitoring is disabled in favor of a fixed price amount, the
percentage threshold is unavailable and the qualifying percentage count is
zero.

## Storage diagnostics and backup

Catalog mode publishes `sensor.price_watch_storage`. Its state is `ok` after a
successful read and `warning` when Price Watch reports a catalog persistence
failure before stopping. Attributes contain the total observation count,
distinct observed-product count, first and last inserted observation times and
allocated SQLite bytes. The values are diagnostics only: Price Watch performs
no automatic deletion, compaction or vacuum. The
`reclaimable_size_bytes` attribute reports allocated free pages which SQLite
can reuse after explicit retention; it does not imply that the file shrank.

The catalog database remains `/data/catalog.sqlite3`. Include the Price Watch
App in a Home Assistant full or partial backup before maintenance or a future
retention migration. Restore it through the Home Assistant backup workflow;
do not replace the database while the App is running. Version 0.23.0 does not
execute maintenance backups itself and does not change schema version 4.

Version 0.24.0 provides a separate CLI `maintenance` command for operators who
have deliberately stopped every writer and can access the catalog database.
Without `--apply` it only previews removable and protected counts. Apply
requires a distinct new backup file and preserves the latest state and
historical-high price for every product and currency. The Home Assistant App
never invokes this command, exposes no deletion option and performs no
automatic vacuum. Do not run retention directly against `/data/catalog.sqlite3`
while the App is running.

To see the impact of a retention window without changing the database, add a
positive optional `retention_preview_days` value in the App configuration and
restart the App. After a successful catalog cycle,
`sensor.price_watch_maintenance` uses the removable observation count as its
state and reports the exact cutoff, total, retained and protected counts as
attributes. With version 0.26.0 the sensor reports `apply_available: true`.
Omitting the option preserves the previous behavior and does not create the
sensor or enable an apply command.

Normal monitoring invokes only the read-only planner. It never schedules
retention, creates a maintenance backup, deletes observations or vacuums
SQLite. To apply a reviewed non-zero plan from Home Assistant, create a script
with this action:

```yaml
sequence:
  - action: hassio.addon_stdin
    data:
      addon: local_price_watch
      input: >-
        {"command":"apply_retention","confirmation":"APPLY_RETENTION","expected_removable_observation_count":{{ states('sensor.price_watch_maintenance') | int(-1) }}}
mode: single
```

Expose that script on the dashboard only after reviewing the maintenance
sensor. Calling it sends the displayed removable count once. The App obtains a
fresh plan while holding the same lock as catalog synchronization. If the
count changed, the command is rejected without creating a backup or deleting
anything. A matching zero count is a successful no-op. A matching positive
count creates a unique complete database backup below
`/data/retention-backups` before applying the existing retention policy. The
sensor is refreshed after each accepted outcome.

The confirmation text is intentionally exact and case-sensitive. Do not build
an automation or schedule around this script. Retention removes historical
observations selected by the documented policy; restoring them requires the
generated App-data backup or a Home Assistant backup. The operation preserves
the latest observation and historical-high price observations for each product
and currency, and does not delete catalog references or notification
reservations. The separate stopped-App CLI maintenance flow remains available.

The REST-created product states are not entity-registry-backed. To test email
delivery independently, call `notify.send_message` for the configured notify
entity in Home Assistant Developer Tools.

## Stop, restart and recovery acceptance

Version 0.28.0 handles the Supervisor termination request as a normal App
shutdown. To verify a managed installation before the stable release:

1. wait for a healthy cycle and record the `observation_count` attribute from
   `sensor.price_watch_storage`;
2. stop Price Watch from its App information page and confirm that its latest
   log ends with `watch stopped` rather than an application error;
3. start Price Watch again and wait for the next completed catalog cycle;
4. confirm `sensor.price_watch_catalog` is `ok`, the existing sensor entity IDs
   are unchanged, and `observation_count` is not lower than the recorded value;
5. confirm the daily digest is not sent again for a local date already
   reserved before the restart.

Keep the Home Assistant backup and the checksummed migration ZIP created for
the v0.27 migration throughout this acceptance period. They remain the
supported recovery artifacts. Do not replace `/data/catalog.sqlite3` while the
App is running and do not uninstall the retained local App until acceptance is
complete.

## Daily delivery evidence (1.4.0)

The sensor `sensor.price_watch_digest_delivery` reports the latest date:

- `ready`: a safe retry can prepare the digest on a normal eligible cycle;
- `preparing`: products and message are being prepared;
- `sending`: the handoff marker is durable; external outcome is not yet confirmed;
- `accepted`: Home Assistant's service call returned successfully;
- `uncertain`: the external outcome cannot be proven, so no automatic resend;
- `legacy_reserved`: an older reservation is retained without reclassifying it.

`promotion_missing` records use of the banner-failure notice. After 30 minutes
from the configured time, a later normal cycle sends despite an operational
banner failure. A normally absent banner is not an error.

For `uncertain`, verify external delivery evidence before authorizing a resend.
A successful HA response does not guarantee mailbox arrival. Do not delete
reservations to force delivery: this can produce duplicate messages and distort
new-offer baselines. Existing notification settings are unchanged.

Preserve a pre-update App backup before schema 8→9 migration. Rollback requires
restoring the App's pre-update data; an old binary cannot read schema 9.

The evidence timestamp uses the supplied monitoring-cycle start time. It is
not an exact per-response timestamp or a destination-mailbox delivery time.

## Price history and value (1.5.0)

The daily email shows recorded minima for 30/90 local calendar days, the median
of previous daily closing prices, observed-day counts, retained history span and
last decrease between observed daily closing prices. These describe available,
same-currency observations retained by Price Watch. They do not guarantee the
shop's true minimum between checks; gaps and removed history are not reconstructed.

A supported rating needs at least seven previous observed days and a current
observation within one hour. At least 10% below usual is good; also matching the
observed 90-day minimum is excellent. Short history and stale prices carry clear
labels. Existing reference discounts remain qualification criteria and can differ
from the new comparison with usual price. No new email is sent on upgrade.

The calculation reads existing data only; SQLite remains schema 9. History
analysis adds work only when preparing a new eligible digest, not every cycle.

## Osobní hlídání v1.6

V Home Assistantu otevřete **Nastavení → Aplikace → Price Watch → Konfigurace**.
Vyplňte nové položky, uložte a restartujte Price Watch. Nastavení platí pro další
denní přehled; neodesílá další e-mail v den, kdy už byl přehled odeslán.
Výchozí seznamy oblíbených, cílů, skrytých produktů i filtrů jsou prázdné.

Příklad YAML (ukázkové odkazy nahraďte skutečnými odkazy produktů z lidl.cz):

```yaml
favorite_product_urls:
  - https://www.lidl.cz/p/parkside-vyrobek/p100123456
target_prices:
  - url: https://www.lidl.cz/p/parkside-vyrobek/p100123456
    amount: "799.00"
    currency: CZK
hidden_product_urls:
  - https://www.lidl.cz/p/parkside-jiny-vyrobek/p100987654
included_categories:
  - zahrada
  - akumulatory_nabijecky
```

`amount` je nezáporné desetinné číslo v uvozovkách s tečkou. Měna může být CZK
nebo EUR, při vynechání se použije CZK. Cíl je dosažen při ceně **nejvýše**
nastavené částky, ve stejné měně a s úspěšným ověřením v poslední hodině.
Starší údaj se označí jako neověřený; měny se nepřepočítávají.

Skrytí má přednost před oblíbeným produktem i cílem. Dostupné oblíbené a hlídané
produkty se zobrazí i bez slevy nebo nad cílovou cenou a obejdou filtr kategorií.
Ostatní nabídky musí splnit běžný práh slevy a alespoň jednu vybranou kategorii.
Prázdné `included_categories: []` propouští všechny kategorie. Nedostupné a
potvrzeně chybějící produkty se do přehledu nezařazují. Skrytí ani odebrání
oblíbeného produktu nemaže katalog nebo cenovou historii. Tato nastavení mění
denní přehled; samostatně zapnuté individuální notifikace mají vlastní pravidla.

Kategorie se určují podle slov v názvu, nikoli podle oficiální taxonomie Lidl.
Výchozí názvy jsou `zahrada`, `akumulatory_nabijecky`, `prislusenstvi`,
`pracovni_odevy`; vše bez shody spadá do `ostatni`. Velikost písmen a diakritika
nerozhodují, hledají se celá slova nebo fráze. Produkt může mít více kategorií.
Položkou `watch_category_rules` můžete výchozí pravidla nahradit vlastními:

```yaml
watch_category_rules:
  - name: moje_naradi
    keywords:
      - vrtací kladivo
      - sada bitů
included_categories:
  - moje_naradi
  - ostatni
```

Názvy kategorií používejte malými písmeny bez diakritiky, s číslicemi a
podtržítky. `ostatni` je vyhrazená zbytková kategorie. Neznámé filtry, duplicitní
produkty ve stejném seznamu a neplatné cíle způsobí chybu konfigurace.
Odkazy mohou obsahovat sledovací parametry; identitou je koncové číslo `p…`,
takže změna názvu v URL sledování nepřeruší. Nový oblíbený nebo cílový odkaz
se zařadí do běžného obnovování katalogu; platnost a značku ověří poskytovatel.

Přehled řadí dosažené cíle, ostatní hlídané produkty, nové slevy a ostatní slevy.
Uvnitř skupin zachovává hodnocení výhodnosti v1.5. Hlídání používá společný limit
200 dodatečných kontrol před přehledem; neověřené cíle neoznačí jako dosažené.
