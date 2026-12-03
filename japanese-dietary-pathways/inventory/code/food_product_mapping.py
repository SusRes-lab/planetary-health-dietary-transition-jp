"""NHNS food group -> IDEA v3.4 activity mapping (one documented method per group).

NHNS food-group quantities are edible weights as consumed (energy densities in
NHNS 2015 Table 9 identify cooked rice, boiled noodles, prepared tea, etc.).
IDEA v3.4 reports impacts per reference flow of a product (1 kg, 1 L or 1 kg of
flour input). Crops, eggs and fishery products are harvested or landed products
that include inedible parts. Meat cuts and manufactured foods are finished.

Methods
  UNIT    finished product; unit conversion only (L = kg / density)
  REFUSE  edible -> harvested/landed product, factor 1/(1 - refuse); refuse from
          MEXT Standard Tables of Food Composition in Japan 2020 (8th ed.), or
          FAO Fisheries Technical Paper 309 edible-flesh yield where MEXT lists
          only fillets
  PREP    prepared -> raw/dry product using a MEXT weight-change ratio
  RATIO   group nutrient density / reference product nutrient density
  MIX     group split between products using energy densities
Factors are kg (or L, or kg flour) of IDEA product per kg of NHNS food.
"""
E = lambda r: 1 / (1 - r)
FLOUR_C, RICE_C = .752, .370 * 2.1   # NHNS 2015 Table 9 internal references
SOY_P, AZUKI_P, AZUKI_C = .338, .208, .59
def U(code, unit='kg', d=1.0, dl=None, dh=None):
    return [(code, unit, 1/d, 1/(dh or d), 1/(dl or d))]
def RF(code, r, lo=None, hi=None):
    return [(code, 'kg', E(r), E(r if lo is None else lo), E(r if hi is None else hi))]
C = {}
C.update({
 1: ('PREP','B',[('096111000pJPN','kg',1/2.1,1/2.2,1/2.0)],'cooked rice to polished rice, MEXT weight-change rate 210% (200-220%)'),
 2: ('RATIO','B',[('096111000pJPN','kg',.447/RICE_C,.9*.447/RICE_C,1.1*.447/RICE_C)],'rice products to polished rice, carbohydrate ratio 0.447/0.777'),
 3: ('UNIT','A',U('096211000pJPN'),'wheat flour'),
 4: ('RATIO','B',[('097111000pJPN','kg-小麦粉',.475/FLOUR_C,.55,.75)],'bread to flour input, carbohydrate ratio 0.475/0.752'),
 5: ('RATIO','C',[('097112000pJPN','kg-小麦粉',.50,.35,.65)],'sweet buns, flour input 0.50 (0.35-0.65); fillings preclude a carbohydrate ratio'),
 6: ('RATIO','B',[('099214000pJPN','kg-小麦粉',.260/FLOUR_C,.85*.260/FLOUR_C,1.15*.260/FLOUR_C)],'boiled noodles to flour input, carbohydrate ratio 0.260/0.752'),
 7: ('RATIO','B',[('099211000pJPN','kg-小麦粉',.588/FLOUR_C,.70,.85)],'instant noodles (dry, 4.24 kcal/g) to flour input, carbohydrate ratio'),
 8: ('PREP','B',[('099213000pJPN','kg-小麦粉',1/2.2,.284/FLOUR_C,1/2.2)],'boiled pasta to dry pasta, MEXT weight-change rate 220%; low = carbohydrate ratio'),
 9: ('RATIO','B',[('096211000pJPN','kg',.364/FLOUR_C,.85*.364/FLOUR_C,1.15*.364/FLOUR_C)],'other wheat products to wheat flour, carbohydrate ratio (was 1:1 other milled grain)'),
 10: ('RATIO','B',[('099212000pJPN','kg-小麦粉',.252/FLOUR_C,.25,.40)],'boiled soba to flour input, carbohydrate ratio 0.252/0.752'),
 11: ('RATIO','B',[('011411000pJPN','kg',3.902/3.41,1.0,1.2)],'maize products (3.90 kcal/g) to maize grain, energy ratio, MEXT 01131 341 kcal'),
 12: ('RATIO','B',[('096900000mJPN','kg',1.530/3.29,.40,.60)],'other cereals (cooked, 1.53 kcal/g) to milled grain, energy ratio, MEXT 01006 329 kcal'),
 13: ('REFUSE','B',RF('011511000pJPN',.09),'MEXT 02006 sweet potato peeled, refuse 9%'),
 14: ('REFUSE','B',RF('011512000pJPN',.10),'MEXT 02017 potato peeled, refuse 10%'),
 15: ('MIX','C',[('012313000pJPN','kg',.62*E(.15),.56*E(.15),.62*E(.25))],'taro share 0.62 from energy (konjac 5, taro 53 kcal/100 g, MEXT 02003/02010) x 1/(1-0.15)'),
 16: ('RATIO','B',[('099111000pJPN','kg',2.322/3.38,.60,1.0)],'starch products to starch, energy ratio, MEXT 02034 338 kcal'),
 17: ('UNIT','A',U('095200000mJPN'),'sugar and sweeteners'),
 18: ('RATIO','B',[('011311000pJPN','kg',.172/SOY_P,.45,.55)],'whole soybean products to dry soybean, protein ratio, MEXT 04023 33.8 g'),
 19: ('UNIT','A',U('099311000pJPN'),'tofu'),
 20: ('UNIT','A',U('099311000pJPN'),'fried tofu, same IDEA product class'),
 21: ('RATIO','B',[('011311000pJPN','kg',.165/SOY_P,.45,.55)],'natto to dry soybean, protein ratio (was tofu inventory); fermentation energy excluded'),
 22: ('RATIO','B',[('011311000pJPN','kg',.034/SOY_P,.08,.12)],'other soy products (mainly soy milk) to dry soybean, protein ratio (was tofu inventory)'),
 23: ('MIX','B',[('011312000pJPN','kg',.077/AZUKI_P,.85*.077/AZUKI_P,1.15*.077/AZUKI_P),('095200000mJPN','kg',.376-.077/AZUKI_P*AZUKI_C,.10,.20)],'other pulses and bean paste: azuki by protein ratio (MEXT 04001 20.8 g) plus sugar by residual carbohydrate'),
 24: ('REFUSE','C',RF('011314000pJPN',.125,0,.30),'nuts and seeds, MEXT median refuse 12.5% (peanut in shell 30%, sesame 0%)'),
 25: ('REFUSE','B',RF('012112000mJPN',.03,.02,.03),'MEXT 06182 tomato 3%'),
 26: ('REFUSE','B',RF('012312000pJPN',.03),'MEXT 06212 carrot 3%'),
 27: ('REFUSE','B',RF('012212000pJPN',.10),'MEXT 06267 spinach 10%'),
 28: ('REFUSE','B',RF('012113000mJPN',.15),'MEXT 06245 green pepper 15%'),
 29: ('REFUSE','C',RF('012219000pJPN',.125,.07,.15),'median MEXT refuse of 12 green-yellow vegetables 12.5% (IQR 7-15%)'),
 30: ('REFUSE','B',RF('012211000pJPN',.15),'MEXT 06061 cabbage 15%'),
 31: ('REFUSE','B',RF('012111000mJPN',.02),'MEXT 06065 cucumber 2%'),
 32: ('REFUSE','B',RF('012311000pJPN',.10),'MEXT 06132 daikon 10%'),
 33: ('REFUSE','B',RF('012215000pJPN',.06),'MEXT 06153 onion 6%'),
 34: ('REFUSE','B',RF('012214000pJPN',.06),'MEXT 06233 Chinese cabbage 6%'),
 35: ('REFUSE','C',RF('012219000pJPN',.20,.095,.45),'median MEXT refuse of 12 light-coloured vegetables 20% (IQR 9.5-45%)'),
 36: ('UNIT','A',U('101112000pJPN','L',1.04,1.02,1.06),'vegetable juice, density 1.04'),
 37: ('UNIT','A',U('093211000pJPN'),'pickles'),
 38: ('UNIT','A',U('093211000pJPN'),'pickles'),
 39: ('REFUSE','B',RF('012117000pJPN',.02),'MEXT 07012 strawberry 2%'),
 40: ('REFUSE','B',RF('013211000pJPN',.20),'MEXT 07027 satsuma mandarin 20%'),
 41: ('REFUSE','B',RF('013419000pJPN',.40),'MEXT 07107 banana 40%'),
 42: ('REFUSE','B',RF('013111000pJPN',.15,.08,.15),'MEXT 07148 apple peeled 15% (unpeeled 8%)'),
 43: ('REFUSE','C',RF('013900000mJPN',.15,.15,.40),'median MEXT refuse of 11 other fruits 15% (IQR 15-40%)'),
 44: ('UNIT','C',U('093112000pJPN'),'jam represented by canned fruit; no IDEA jam product'),
 45: ('UNIT','A',U('101112000pJPN','L',1.038,1.02,1.06),'fruit juice, density 1.038'),
 46: ('REFUSE','B',RF('012412000mJPN',.125,.06,.20),'median MEXT refuse of 6 cultivated mushrooms 12.5% (6-20%)'),
 47: ('REFUSE','C',RF('033113000mJPN',.35,0,.35),'seaweed mostly hydrated (0.23 kcal/g); MEXT 09039 wakame raw 35%, dried nori/kombu 0%'),
})
C.update({
 48: ('REFUSE','B',RF('031600000mJPN',.575,.55,.60),'MEXT 10003 horse mackerel 55%, 10047 sardine 60%'),
 49: ('REFUSE','B',RF('031400000mJPN',.38,.38,.50),'FAO FTP 309 salmon edible flesh 62% of whole fish (skinless fillet 50%); MEXT lists cuts only'),
 50: ('REFUSE','B',RF('031800000mJPN',.50,.45,.60),'MEXT 10192 sea bream 50% (grunt 45%, alfonsino 60%)'),
 51: ('REFUSE','B',RF('031100000mJPN',.42,.38,.54),'FAO FTP 309 tuna edible flesh 58% (skipjack 62%, skipjack fillet 46%); MEXT lists cuts only'),
 52: ('REFUSE','C',RF('031949000mJPN',.43,.36,.59),'FAO FTP 309 edible-flesh median 57% (saury 64, chub mackerel 57, amberjack 53, cod 41)'),
 53: ('REFUSE','B',RF('032119000mJPN',.70,.60,.75),'MEXT shellfish median 70% (clam 70, corbicula 75, oyster 75, hard clam 60, scallop 50)'),
 54: ('REFUSE','B',RF('035100000mJPN',.25,.15,.30),'MEXT squid/octopus median 25% (squid 30, spear squid 25, octopus 15)'),
 55: ('REFUSE','B',RF('034100000mJPN',.55,.50,.70),'MEXT crustacean median 55% (kuruma prawn 55, shiba shrimp 50, crab 70)'),
 56: ('REFUSE','C',RF('092400000mJPN',.125,0,.35),'salted/dried fish, MEXT median 12.5% (opened dried 35, mezashi 15, shirasu 0)'),
 57: ('UNIT','A',U('092119000pJPN'),'canned fish'),
 58: ('UNIT','A',U('092900000mJPN'),'tsukudani and other fish products'),
 59: ('UNIT','A',U('092312000pJPN'),'fish paste products'),
 60: ('UNIT','A',U('092311000pJPN'),'fish ham and sausage'),
 61: ('UNIT','A',U('091111200pJPN'),'beef cuts (deboned), raw'),
 62: ('UNIT','A',U('091111201pJPN'),'pork cuts (deboned), raw'),
 63: ('UNIT','A',U('091212000pJPN'),'ham and sausage'),
 64: ('UNIT','A',U('091111204pJPN'),'other livestock meat cuts'),
 65: ('REFUSE','B',RF('091911000pJPN',.025,0,.10),'broiler parts, MEXT median 2.5% (thigh 0, breast 0, tenderloin 5, wing 35)'),
 66: ('REFUSE','B',RF('091911000pJPN',.025,0,.10),'other poultry, as broiler'),
 67: ('UNIT','C',U('091111000mJPN'),'offal represented by beef/pork cuts average (was other-livestock cuts)'),
 68: ('UNIT','C',U('039900000mJPN'),'whale meat, other aquatic animals'),
 69: ('UNIT','A',U('091200000mJPN'),'other meat products'),
 70: ('REFUSE','B',RF('017211000pJPN',.14),'MEXT 12004 hen egg, shell refuse 14%'),
 71: ('UNIT','A',U('091311000pJPN','L',1.03,1.02,1.04),'milk, density 1.03'),
 72: ('UNIT','A',U('091412000pJPN'),'cheese'),
 73: ('UNIT','C',U('091312000pJPN','L',1.01,1.0,1.03),'yogurt and lactic drinks; IDEA has milk drinks and lactic drinks only'),
 74: ('UNIT','A',U('091419000pJPN'),'other dairy products'),
 75: ('UNIT','A',U('091419000pJPN'),'other dairy products'),
 76: ('UNIT','A',U('091411000pJPN'),'butter'),
 77: ('UNIT','A',U('098312000pJPN'),'margarine'),
 78: ('UNIT','A',U('098100000mJPN'),'vegetable oils'),
 79: ('UNIT','A',U('098200000mJPN'),'animal fats'),
 80: ('UNIT','A',U('098319000pJPN'),'other edible fats'),
 81: ('UNIT','A',U('097212000pJPN'),'Japanese confectionery'),
 82: ('UNIT','A',U('097211000pJPN'),'cakes and pastries'),
 83: ('UNIT','A',U('097311000pJPN'),'biscuits'),
 84: ('UNIT','A',U('097911000pJPN'),'candy'),
 85: ('UNIT','A',U('097919000pJPN'),'other confectionery'),
 86: ('UNIT','A',U('102300000mJPN','L',.997,.99,1.0),'sake'),
 87: ('UNIT','A',U('102211000pJPN','L',1.005,1.0,1.01),'beer'),
 88: ('UNIT','C',U('102100000mJPN','L',.998,.99,1.0),'wine, spirits and other alcohol represented by fruit wine'),
 89: ('PREP','B',[('103112000pJPN','kg',10/430,15/650,10/300)],'tea infusion to tea leaves, MEXT 16037 sencha infusion 10 g per 430 mL'),
 90: ('MIX','B',None,'coffee: ready-to-drink share 0.085 from energy (MEXT 16045 brewed 4, 16047 coffee drink 38 kcal/100 g, group 6.9); brewed share 10 g roasted beans per 150 mL (MEXT 16045); RTD share 0-0.2'),
 91: ('MIX','C',None,'other beverages: bottled water and carbonated drink mixture from energy'),
 92: ('UNIT','A',U('094311000pJPN','L',1.10,1.08,1.12),'sauces, density 1.10'),
 93: ('UNIT','A',U('094211203pJPN','L',1.12,1.10,1.18),'soy sauce, density 1.12 (1.10-1.18)'),
 94: ('UNIT','A',U('162412000pJPN'),'edible salt'),
 95: ('UNIT','A',U('094319200pJPN'),'mayonnaise'),
 96: ('UNIT','A',U('094100000mJPN'),'miso'),
 97: ('UNIT','C',U('094919000pJPN'),'other seasonings (1.07 kcal/g), heterogeneous'),
 98: ('UNIT','A',U('094911000pJPN'),'spices'),
})

def components(fid, cola_frac):
    m, cls, comps, basis = C[fid]
    if fid == 90:
        f, lo, hi, beans = (.069 - .04) / (.38 - .04), 0., .2, 10 / 150
        comps = [('103211000pJPN','kg',(1-f)*beans,(1-lo)*beans,(1-hi)*beans), ('101113000pJPN','L',f,lo,hi)]
    if fid == 91:
        comps = [('101115000pJPN','L',1-cola_frac,1-cola_frac,1-cola_frac), ('101111000pJPN','L',cola_frac,cola_frac,cola_frac)]
    return m, cls, comps, basis

def build(lci, met_cols, cola_frac):
    """One row per FoodID. Impacts are per g of NHNS food (activity_per_g = 1)."""
    import pandas as pd
    rows = []
    for fid in range(1, 99):
        m, cls, comps, basis = components(fid, cola_frac)
        for c in comps: assert str(lci.at[c[0], '単位']) == c[1], (fid, c, lci.at[c[0], '単位'])
        tot = {k: [0., 0., 0.] for k in met_cols}
        for code, unit, cen, lo, hi in comps:
            flow = float(lci.at[code, '基準フロー'])
            for k, col in met_cols.items():
                v = float(lci.at[code, col]) / flow / 1000
                tot[k][0] += cen * v; tot[k][1] += lo * v; tot[k][2] += hi * v
        g = next(iter(met_cols))
        row = dict(FoodID=fid, Method=m, Class=cls, IDEA_code=' + '.join(c[0] for c in comps),
                   IDEA_product=' + '.join(str(lci.at[c[0], 'IDEA製品名']) for c in comps),
                   Reference_unit=' + '.join(c[1] for c in comps), Factor_central=' + '.join(f'{c[2]:.4g}' for c in comps),
                   Factor_low=' + '.join(f'{c[3]:.4g}' for c in comps), Factor_high=' + '.join(f'{c[4]:.4g}' for c in comps),
                   activity_per_g=1.0, activity_low_per_g=tot[g][1] / tot[g][0], activity_high_per_g=tot[g][2] / tot[g][0],
                   Conversion_basis=basis, **{k: tot[k][0] for k in met_cols})
        rows.append(row)
    return pd.DataFrame(rows)
