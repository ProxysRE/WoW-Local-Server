"""Exercise the startup migration on an isolated MySQL fixture, never a game realm."""
import os
from pathlib import Path
import shlex
import subprocess
import uuid

ROOT=Path(__file__).resolve().parents[1]
SQL=(ROOT/'features/blademaster/sql/009_northshire_start.sql').read_text(encoding='utf-8')
MYSQL=shlex.split(os.environ.get('BLADEMASTER_TEST_MYSQL','mysql -uroot -proot'))
SCHEMA='''
CREATE TABLE creature_template (entry INT PRIMARY KEY,name VARCHAR(100),npcflag INT DEFAULT 0);
CREATE TABLE trainer (Id INT PRIMARY KEY,Type INT,Requirement INT);
CREATE TABLE creature (guid INT PRIMARY KEY AUTO_INCREMENT,id INT,map INT,zoneId INT DEFAULT 0,areaId INT DEFAULT 0,spawnMask INT DEFAULT 1,phaseMask INT DEFAULT 1,position_x FLOAT DEFAULT 0,position_y FLOAT DEFAULT 0,position_z FLOAT DEFAULT 0,orientation FLOAT DEFAULT 0,spawntimesecs INT DEFAULT 120,wander_distance FLOAT DEFAULT 0,MovementType INT DEFAULT 0,Comment TEXT);
CREATE TABLE playercreateinfo_skills (raceMask INT,classMask INT,skill INT,`rank` INT,`comment` TEXT,PRIMARY KEY(raceMask,classMask,skill));
CREATE TABLE playercreateinfo_spell_custom (racemask INT,classmask INT,Spell INT,Note TEXT,PRIMARY KEY(racemask,classmask,Spell));
CREATE TABLE quest_template (ID INT PRIMARY KEY,QuestType INT DEFAULT 2,QuestLevel INT DEFAULT 1,MinLevel INT DEFAULT 1,QuestSortID INT DEFAULT 0,QuestInfoID INT DEFAULT 0,RewardXPDifficulty INT DEFAULT 0,AllowableRaces INT DEFAULT 0,LogTitle TEXT,LogDescription TEXT,QuestDescription TEXT,QuestCompletionLog TEXT);
CREATE TABLE quest_template_addon (ID INT PRIMARY KEY,AllowableClasses INT DEFAULT 0,PrevQuestID INT DEFAULT 0,SpecialFlags INT DEFAULT 0);
CREATE TABLE quest_template_locale (ID INT,locale VARCHAR(4),Title TEXT,Details TEXT,Objectives TEXT,CompletedText TEXT,PRIMARY KEY(ID,locale));
CREATE TABLE quest_offer_reward (ID INT PRIMARY KEY,RewardText TEXT);
CREATE TABLE creature_queststarter (id INT,quest INT,PRIMARY KEY(id,quest));
CREATE TABLE creature_questender (id INT,quest INT,PRIMARY KEY(id,quest));
INSERT INTO creature_template VALUES (197,'Marshal McBride',2),(911,'Llane Beshere',49),(910001,'Наставник Мастеров клинка',49),(1,'Unrelated',0);
INSERT INTO trainer VALUES (910001,0,10),(1,0,1);
INSERT INTO creature (guid,id,map,position_x,position_y,position_z,orientation) VALUES (79964,911,0,-8918.36,-208.411,82.3088,6.05629),(1,1,0,0,0,0,0);
INSERT INTO quest_template (ID,LogTitle,RewardXPDifficulty) VALUES (3100,'Simple Letter',1),(1,'Unrelated',0);
INSERT INTO quest_template_addon VALUES (3100,1,7,4);
INSERT INTO creature_queststarter VALUES (197,3100);
INSERT INTO creature_questender VALUES (911,3100);
INSERT INTO playercreateinfo_skills VALUES (1,1,415,0,'Warrior cloth');
'''


def run(sql,db=None,check=True):
    p=subprocess.run(MYSQL+['--default-character-set=utf8mb4','--batch','--skip-column-names']+(['--database='+db] if db else []),input=sql,text=True,encoding='utf-8',stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if check and p.returncode: raise RuntimeError(p.stderr)
    return p


def test(case):
    db='bm_startup_'+uuid.uuid4().hex
    run('CREATE DATABASE '+db+' CHARACTER SET utf8mb4;')
    try:
        run(SCHEMA,db)
        if case=='success':
            run(SQL,db)
            query="SELECT COUNT(*) FROM creature WHERE id=910001; SELECT npcflag FROM creature_template WHERE entry=910001; SELECT COUNT(*) FROM playercreateinfo_skills WHERE classMask=512 AND skill=415; SELECT COUNT(*) FROM playercreateinfo_spell_custom WHERE classmask=512 AND Spell=9078; SELECT AllowableClasses,PrevQuestID,SpecialFlags FROM quest_template_addon WHERE ID=910100; SELECT id FROM creature_queststarter WHERE quest=910100; SELECT id FROM creature_questender WHERE quest=910100; SELECT LogTitle FROM quest_template WHERE ID=3100; SELECT COUNT(*) FROM creature WHERE guid=1 AND id=1;"
            expected='1\n51\n1\n1\n512\t7\t0\n197\n910001\nSimple Letter\n1\n'
            assert run(query,db).stdout==expected
            assert run('SELECT COUNT(*) FROM playercreateinfo_skills WHERE classMask=512 AND skill IN (98,162); SELECT COUNT(*) FROM playercreateinfo_spell_custom WHERE classmask=512 AND Spell IN (203,668);',db).stdout=='2\n2\n'
            run(SQL,db)
            assert run(query,db).stdout==expected,'Migration changed state on second application'
            anchor=run("SELECT ROUND(SQRT(POW(c.position_x-a.position_x,2)+POW(c.position_y-a.position_y,2)),2),ABS(c.position_z-a.position_z)<0.001 FROM creature c JOIN creature a ON a.id=911 WHERE c.id=910001;",db).stdout
            distance,same_height=anchor.strip().split('\t')
            assert abs(float(distance)-1.5)<0.02 and same_height=='1',anchor
        else:
            changes={'foreign-quest':"INSERT INTO quest_template (ID,LogTitle) VALUES(910100,'Foreign');",'missing-anchor':"DELETE FROM creature WHERE id=911;",'wrong-trainer':"UPDATE trainer SET Requirement=1 WHERE Id=910001;"}
            run(changes[case],db)
            result=run(SQL,db,check=False)
            assert result.returncode,'Expected guard to reject '+case
            assert 'Duplicate entry' in result.stderr,result.stderr
            assert run('SELECT COUNT(*) FROM playercreateinfo_skills WHERE classMask=512; SELECT COUNT(*) FROM creature WHERE id=910001;',db).stdout=='0\n0\n','Guard allowed persistent writes'
        print('PASS:',case)
    finally:run('DROP DATABASE '+db+';')


def test_market_prices():
    db='bm_market_'+uuid.uuid4().hex
    run('CREATE DATABASE '+db+' CHARACTER SET utf8mb4;')
    try:
        run('CREATE TABLE mod_auctionmarket_item (item INT PRIMARY KEY,max_units INT,max_lots INT,stack_size INT,restock_seconds INT,allow_filtered INT); INSERT INTO mod_auctionmarket_item VALUES(13926,3,1,1,600,0);',db)
        migration=(ROOT/'overlays/mod-ah-bot/data/sql/db-world/2026_12_10_00_auction_market_professions.sql').read_text()
        run(migration,db)
        run('INSERT INTO mod_auctionmarket_price VALUES (10940,777);',db)
        run(migration,db)
        assert run('SELECT base_price FROM mod_auctionmarket_price WHERE item=10940; SELECT max_units FROM mod_auctionmarket_item WHERE item=13926; SELECT COUNT(*) FROM mod_auctionmarket_item;',db).stdout=='777\n3\n3\n'
        print('PASS: auction price schema idempotency and operator overrides')
    finally:run('DROP DATABASE '+db+';')


def test_live_coefficients_and_town_trainers():
    db='bm_live_'+uuid.uuid4().hex
    run('CREATE DATABASE '+db+' CHARACTER SET utf8mb4;')
    try:
        run(SCHEMA,db)
        names=['gtchancetomeleecrit','gtchancetospellcrit','gtregenhpperspt','gtregenmpperspt','gtoctregenhp']
        for name in names:
            run('CREATE TABLE '+name+'_dbc (ID INT PRIMARY KEY,Data FLOAT);',db)
            rows=[(300+i,0.004118 if i==2 else 0.00355 if i==5 else 0.001) for i in range(100)]
            rows += [(900+i,0.01) for i in range(100)]
            rows += [(100+i,0.003) for i in range(100)]
            run('INSERT INTO '+name+'_dbc VALUES '+','.join('(%s,%s)'%row for row in rows)+';',db)
        for name in ['gtchancetomeleecritbase','gtchancetospellcritbase']:
            run('CREATE TABLE '+name+'_dbc (ID INT PRIMARY KEY,Data FLOAT); INSERT INTO '+name+'_dbc VALUES (3,-0.00295),(9,0.2),(1,0.031);',db)
        run('CREATE TABLE gtoctclasscombatratingscalar_dbc (ID INT PRIMARY KEY,Data FLOAT); INSERT INTO gtoctclasscombatratingscalar_dbc VALUES '+','.join('(%s,1)'%i for i in range(97,129))+';',db)
        migration=(ROOT/'features/blademaster/sql/010_live_stat_coefficients.sql').read_text()
        for _ in range(2): run(migration,db)
        for name in names:
            assert run('SELECT COUNT(*) FROM '+name+'_dbc b JOIN '+name+'_dbc r ON r.ID=b.ID-600 WHERE b.ID BETWEEN 900 AND 999 AND b.Data=r.Data; SELECT COUNT(*) FROM '+name+'_dbc WHERE ID BETWEEN 100 AND 199 AND ABS(Data-0.003)<0.000001;',db).stdout=='100\n100\n'
        stats=run('SELECT ROUND((b.Data+25*r.Data)*100,4) FROM gtchancetomeleecritbase_dbc b JOIN gtchancetomeleecrit_dbc r ON r.ID=902 WHERE b.ID=9; SELECT ROUND((b.Data+31*r.Data)*100,4) FROM gtchancetomeleecritbase_dbc b JOIN gtchancetomeleecrit_dbc r ON r.ID=905 WHERE b.ID=9;',db).stdout.strip().splitlines()
        assert abs(float(stats[0])-10.0)<0.001 and abs(float(stats[1])-10.71)<0.001,stats
        run('DELETE FROM gtchancetomeleecrit_dbc WHERE ID=399; UPDATE gtchancetomeleecritbase_dbc SET Data=0.123 WHERE ID=9;',db)
        assert run(migration,db,check=False).returncode
        assert abs(float(run('SELECT Data FROM gtchancetomeleecritbase_dbc WHERE ID=9;',db).stdout)-0.123)<0.00001
        run("INSERT INTO creature (id,map,position_x,position_y,position_z,orientation) VALUES (913,0,-9461.85,109.353,57.8784,2.6529),(5479,0,-8689.32,323.237,109.521,1.29154);",db)
        towns=(ROOT/'features/blademaster/sql/011_town_trainers.sql').read_text()
        for _ in range(2):run(towns,db)
        assert run('SELECT COUNT(*) FROM creature WHERE id=910001; SELECT COUNT(*) FROM creature WHERE id IN (911,913,5479);',db).stdout=='2\n3\n'
        for name,anchor in [('Goldshire',913),('Stormwind',5479)]:
            delta=run("SELECT ROUND(SQRT(POW(c.position_x-a.position_x,2)+POW(c.position_y-a.position_y,2)),2),ABS(c.position_z-a.position_z)<0.001 FROM creature c JOIN creature a ON a.id="+str(anchor)+" WHERE c.Comment='Blademaster: "+name+" trainer';",db).stdout.strip().split('\t')
            assert abs(float(delta[0])-1.5)<0.02 and delta[1]=='1',delta
        run('DELETE FROM creature WHERE id=5479;',db)
        assert run(towns,db,check=False).returncode
        assert run('SELECT COUNT(*) FROM creature WHERE id=910001;',db).stdout=='2\n'
        print('PASS: live SQL coefficient overrides, screenshot regression, isolation, guards and town trainers')
    finally:run('DROP DATABASE '+db+';')


if __name__=='__main__':
    for case in ['success','foreign-quest','missing-anchor','wrong-trainer']:test(case)
    test_market_prices()
    test_live_coefficients_and_town_trainers()
