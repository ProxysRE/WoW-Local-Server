"""Native MySQL migration fixtures in disposable schemas; no game database access."""
import os
from pathlib import Path
import shlex
import subprocess
import uuid
SQL=(Path(__file__).resolve().parents[1]/'sql/012_workshop_prototype.sql').read_text()
MYSQL=shlex.split(os.environ['WORKSHOP_TEST_MYSQL'])
DDL='''CREATE TABLE item_template (
entry INT UNSIGNED PRIMARY KEY,class TINYINT UNSIGNED DEFAULT 0,subclass TINYINT UNSIGNED DEFAULT 0,
SoundOverrideSubclass TINYINT DEFAULT -1,name VARCHAR(255) NOT NULL DEFAULT '',displayid INT UNSIGNED DEFAULT 0,
Quality TINYINT UNSIGNED DEFAULT 0,Flags INT UNSIGNED DEFAULT 0,BuyCount TINYINT UNSIGNED DEFAULT 1,
BuyPrice BIGINT DEFAULT 0,SellPrice INT UNSIGNED DEFAULT 0,InventoryType TINYINT UNSIGNED DEFAULT 0,
AllowableClass INT DEFAULT -1,AllowableRace INT DEFAULT -1,ItemLevel SMALLINT UNSIGNED DEFAULT 0,
RequiredLevel TINYINT UNSIGNED DEFAULT 0,maxcount INT DEFAULT 0,stackable INT DEFAULT 1,
dmg_min1 FLOAT DEFAULT 0,dmg_max1 FLOAT DEFAULT 0,dmg_type1 TINYINT UNSIGNED DEFAULT 0,
delay SMALLINT UNSIGNED DEFAULT 1000,bonding TINYINT UNSIGNED DEFAULT 0,Material TINYINT DEFAULT 0,
sheath TINYINT UNSIGNED DEFAULT 0,description VARCHAR(255) NOT NULL DEFAULT '') ENGINE=InnoDB;
CREATE TABLE spell_script_names(spell_id INT,ScriptName VARCHAR(64),PRIMARY KEY(spell_id,ScriptName)) ENGINE=InnoDB;
INSERT INTO item_template(entry,name,description) VALUES(1,'Unrelated','Preserve');'''

def run(sql,db=None,check=True):
    result=subprocess.run(MYSQL+['--default-character-set=utf8mb4','--batch','--skip-column-names']+(['--database='+db] if db else []),input=sql,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if check and result.returncode:raise RuntimeError(result.stderr)
    return result

for case in ['success','foreign_item','foreign_spell','owned_previous']:
    db='workshop_fixture_'+uuid.uuid4().hex;run('CREATE DATABASE '+db+' CHARACTER SET utf8mb4;')
    try:
        run(DDL,db)
        if case=='foreign_item':run("INSERT INTO item_template(entry,name) VALUES(920010,'Foreign');",db)
        if case=='foreign_spell':run("INSERT INTO spell_script_names VALUES(904000,'foreign_script');",db)
        if case=='owned_previous':run("INSERT INTO item_template(entry,name,description,displayid,AllowableClass,bonding) VALUES(920010,'Workshop Prototype Blade','WoW Content Workshop prototype / v1',1,-1,0);",db)
        result=run(SQL,db,check=False)
        if case.startswith('foreign'):
            assert result.returncode,'Foreign ID was not rejected'
            assert run('SELECT COUNT(*) FROM item_template WHERE entry=920010;',db).stdout==('1\n' if case=='foreign_item' else '0\n')
            if case=='foreign_item':assert run('SELECT name FROM item_template WHERE entry=920010;',db).stdout=='Foreign\n'
        else:
            assert result.returncode==0,result.stderr
            expected='920010\t80000\t512\t1\t1\t2\t3200\n'
            query='SELECT entry,displayid,AllowableClass,bonding,dmg_min1,dmg_max1,delay FROM item_template WHERE entry=920010;'
            # Older owned fixture retains its deliberately zero damage: only the owned binding is updated.
            if case=='owned_previous':expected='920010\t80000\t512\t1\t0\t0\t1000\n'
            assert run(query,db).stdout==expected
            run(SQL,db);assert run(query,db).stdout==expected,'Second application changed state'
        assert run('SELECT name,description FROM item_template WHERE entry=1;',db).stdout=='Unrelated\tPreserve\n'
        print('PASS native MySQL:',case)
    finally:run('DROP DATABASE '+db+';')
