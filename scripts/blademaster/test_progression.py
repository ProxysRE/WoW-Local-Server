"""Exercise guarded training DML in SQLite; this is not a MySQL/server test."""
import re
import sqlite3
import unittest
import progression_data

SCHEMA = {
    'creature_template': ('entry INTEGER PRIMARY KEY', 'name', 'subname', 'gossip_menu_id',
                          'minlevel', 'maxlevel', 'faction', 'npcflag', 'unit_class', 'type', 'flags_extra'),
    'creature_template_model': ('CreatureID', 'Idx', 'CreatureDisplayID', 'DisplayScale', 'Probability',
                                'PRIMARY KEY (CreatureID, Idx)'),
    'trainer': ('Id INTEGER PRIMARY KEY', 'Type', 'Requirement', 'Greeting'),
    'creature_default_trainer': ('CreatureId INTEGER PRIMARY KEY', 'TrainerId'),
    'npc_text': ('ID INTEGER PRIMARY KEY', 'text0_0', 'text0_1', 'Probability0'),
    'gossip_menu': ('MenuID', 'TextID', 'PRIMARY KEY (MenuID, TextID)'),
    'gossip_menu_option': ('MenuID', 'OptionID', 'OptionIcon', 'OptionText', 'OptionType', 'OptionNpcFlag',
                           'ActionMenuID', 'BoxMoney', 'BoxText', 'PRIMARY KEY (MenuID, OptionID)'),
    'trainer_spell': ('TrainerId', 'SpellId', 'MoneyCost', 'ReqLevel', 'PRIMARY KEY (TrainerId, SpellId)'),
}


def database():
    conn = sqlite3.connect(':memory:', isolation_level=None)
    for table, columns in SCHEMA.items():
        conn.execute(f'CREATE TABLE {table} (' + ','.join(columns) + ')')
    return conn


def apply(conn):
    text = next(iter(progression_data.sources().values()))
    text = re.sub(r'^--.*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'/\*!.*?\*/;', '', text)
    okay = 0
    for statement in text.split(';'):
        statement = statement.strip().replace('@BM_TRAINING_OK', ':okay')
        if not statement:
            continue
        if statement.startswith('SET `character_set_'):
            continue
        if statement.startswith('SET '):
            expression = statement.split(' = ', 1)[1]
            okay = conn.execute('SELECT ' + expression, {'okay': okay}).fetchone()[0]
            continue
        statement = statement.replace('START TRANSACTION', 'BEGIN').replace('INSERT IGNORE', 'INSERT OR IGNORE')
        conn.execute(statement, {'okay': okay})
    return okay


class TrainingDMLTests(unittest.TestCase):
    def test_install_is_idempotent_and_preserves_other_trainers(self):
        with database() as conn:
            conn.execute("INSERT INTO trainer VALUES (1,0,1,'Warrior')")
            conn.execute('INSERT INTO trainer_spell VALUES (1,78,10,1)')
            self.assertEqual(apply(conn), 1)
            before = list(conn.iterdump())
            self.assertEqual(apply(conn), 1)
            self.assertEqual(list(conn.iterdump()), before)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM trainer_spell WHERE TrainerId=910001').fetchone()[0], 28)
            self.assertEqual(conn.execute('SELECT SpellId FROM trainer_spell WHERE TrainerId=1').fetchone()[0], 78)

    def test_foreign_collisions_leave_every_table_unchanged(self):
        cases = [
            "INSERT INTO creature_template (entry,name) VALUES (910001,'Foreign')",
            "INSERT INTO trainer VALUES (910001,0,10,NULL)",
            "INSERT INTO npc_text (ID,text0_0) VALUES (910001,'Foreign')",
            'INSERT INTO gossip_menu VALUES (910001,100)',
            'INSERT INTO creature_default_trainer VALUES (910001,1)',
            'INSERT INTO gossip_menu_option (MenuID,OptionID) VALUES (910001,5)',
            'INSERT INTO trainer_spell VALUES (910001,903023,0,1)',
            'INSERT INTO creature_template_model VALUES (910001,0,49,1,1)',
        ]
        for statement in cases:
            with self.subTest(statement=statement), database() as conn:
                conn.execute(statement)
                before = list(conn.iterdump())
                self.assertEqual(apply(conn), 0)
                self.assertEqual(list(conn.iterdump()), before)
