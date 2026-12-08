from deposit.datasource.abstract_dbsource import AbstractDBSource

from deposit.utils.fnc_files import (is_local_url, url_to_path)
from deposit.utils.fnc_serialize import (GRAPH_ATTRS)

from collections import defaultdict
import json
from psycopg2 import sql

class DB(AbstractDBSource):
	
	def __init__(self):
		
		AbstractDBSource.__init__(self)	
		
		self._identifiers = {}  # {identifier: [tablename, ...], ...}
	
	def connect(self):
		
		self._identifiers.clear()
		
		return AbstractDBSource.connect(self)
	
	def disconnect(self):
		
		self._identifiers.clear()
		
		return AbstractDBSource.disconnect(self)
	
	def get_current_tables(self):
		
		identifiers = self.get_identifiers()
		ident = self.get_identifier()
		if ident not in identifiers:
			return []
		return identifiers[ident]
	
	def is_deposit_db(self, tables = None):
		
		if tables is None:
			tables = self.get_current_tables()
		for name in [
			"db_meta", "user_tools", "queries", 
			"object_nodes", "object_relations", 
			"class_nodes", "class_relations", 
			"member_nodes", "member_relations",
			]:
			if name not in tables:
				return False
		return True
	
	def is_legacy_db(self, tables = None):
		
		if tables is None:
			tables = self.get_current_tables()
		for name in ["classes", "objects", "local_folder"]:
			if name not in tables:
				return False
		return True
	
	def get_identifiers(self):
		
		if (not self._identifiers):
			collect = defaultdict(list)
			for table in self.get_tables():
				ident = table.split("#")
				if len(ident) == 2:
					ident, name = ident
					collect[ident].append(name)
			self._identifiers = {}
			for ident in collect:
				if self.is_deposit_db(collect[ident]) or self.is_legacy_db(collect[ident]):
					self._identifiers[ident] = collect[ident].copy()
		
		return self._identifiers
	
	def is_valid(self):
		
		was_connected = self.is_connected()
		cursor = self.get_cursor()
		
		ret = (cursor is not None) and (self._identifier in self.get_identifiers())
		
		if not was_connected:
			self.disconnect()
		
		return ret
	
	def delete(self):
		
		identifier = self.get_identifier()
		cursor = self.get_cursor()
		if (identifier is None) or (cursor is None):
			return False
		for table in self.get_current_tables():
			table = "%s#%s" % (identifier, table)
			cursor.execute("DROP TABLE IF EXISTS \"%s\";" % (table))
		cursor.connection.commit()
		self.disconnect()
		self.set_identifier(None)
		
		return True
	
	def load_data(self, progress = None):
		
		if self.is_legacy_db():
			return self.load_legacy_data(progress)
		
		identifier = self.get_identifier()
		
		was_connected = self.is_connected()
		cursor = self.get_cursor()
		schema = self.get_schema()
		
		src_ = GRAPH_ATTRS["source"]
		tgt_ = GRAPH_ATTRS["target"]
		lbl_ = GRAPH_ATTRS["key"]
		id_ = GRAPH_ATTRS["name"]
		relations_ = GRAPH_ATTRS["link"]
		
		data = dict(
			object_relation_graph = dict(
				directed = True,
				multigraph = True,
				graph = {},
				nodes = [],
			),
			class_relation_graph = dict(
				directed = True,
				multigraph = True,
				graph = {},
				nodes = [],
			),
			class_membership_graph = dict(
				directed = True,
				multigraph = False,
				graph = {},
				nodes = [],
			),
			local_folder = None,
			max_order = None,
			user_tools = [],
			queries = {},
			deposit_version = None,
		)
		data["object_relation_graph"][relations_] = []
		data["class_relation_graph"][relations_] = []
		data["class_membership_graph"][relations_] = []
		
		table = identifier + "#db_meta"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		if rows:
			data_table = {}
			for row in rows:
				data_table[row[0]] = json.loads(row[1])
			data["deposit_version"] = data_table.get("deposit_version", None)
			data["local_folder"] = data_table.get("local_folder", None)
			data["max_order"] = data_table.get("max_order", None)
		
		table = identifier + "#object_nodes"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		for row in rows:
			data["object_relation_graph"]["nodes"].append(
				{id_: row[0], "data": json.loads(row[1])}
			)
		
		table = identifier + "#object_relations"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		for row in rows:
			data["object_relation_graph"][relations_].append({
				src_: row[0],
				tgt_: row[1],
				lbl_: row[2],
				"weight": row[3],
			})
		
		table = identifier + "#class_nodes"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		for row in rows:
			data["class_relation_graph"]["nodes"].append(
				{id_: row[0], "data": json.loads(row[1])}
			)
		
		table = identifier + "#class_relations"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		for row in rows:
			data["class_relation_graph"][relations_].append({
				src_: row[0],
				tgt_: row[1],
				lbl_: row[2],
			})
		
		table = identifier + "#member_nodes"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		for row in rows:
			data["class_membership_graph"]["nodes"].append(
				{id_: json.loads(row[0])}
			)
		
		table = identifier + "#member_relations"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		for row in rows:
			data["class_membership_graph"][relations_].append({
				src_: json.loads(row[0]),
				tgt_: json.loads(row[1]),
			})
		
		table = identifier + "#user_tools"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		for row in rows:
			data["user_tools"].append(json.loads(row[0]))
		
		table = identifier + "#queries"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		for row in rows:
			data["queries"][row[0]] = json.loads(row[1])
		
		if not was_connected:
			self.disconnect()
		
		return data
	
	def load_legacy_data(self, progress = None):
		# load data from postgres db (old format)
				
		identifier = self.get_identifier()
		tables = self.get_current_tables()
		
		was_connected = self.is_connected()
		cursor = self.get_cursor()
		schema = self.get_schema()
		
		data = dict(
			classes = {},
			objects = {},
			user_tools = [],
			queries = {},
			local_folder = None,
		)
		
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, identifier + "#local_folder",))
		for row in cursor.fetchall():
			local_folder = json.loads(row[0])
			if is_local_url(local_folder):
				local_folder = url_to_path(local_folder)
			data["local_folder"] = local_folder
			break
		
		table = identifier + "#classes"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		if rows:
			for row in rows:
				data["classes"][row[0]] = json.loads(row[1])
		
		table = identifier + "#objects"
		cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
		rows = cursor.fetchall()
		if rows:
			for row in rows:
				data["objects"][row[0]] = json.loads(row[1])
		
		table = identifier + "#user_tools"
		if table in tables:
			cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
			rows = cursor.fetchall()
			if rows:
				for row in rows:
					data["user_tools"].append(json.loads(row[0]))
		
		table = identifier + "#queries"
		if table in tables:
			cursor.execute("SELECT * FROM %s.\"%s\";" % (schema, table,))
			rows = cursor.fetchall()
			if rows:
				for row in rows:
					data["queries"][row[0]] = json.loads(row[1])
		
		if was_connected:
			self.disconnect()
		
		return data
	
	def save_data(self, 
		db_meta,
		object_nodes, object_relations, 
		class_nodes, class_relations, 
		member_nodes, member_relations, 
		user_tools, queries, 
		progress = None
	):
		# store data in postgres db
		'''
		db_meta = dict(
			deposit_version,
			local_folder,
			max_order,
		)
		object_nodes = [{id: int, data: object_node_data}, ...]
			object_node_data = {
				(optional) descriptors: {descr_name: value or AbstractDType.to_dict(), ...}
				(optional) locations: {descr_name: DGeometry.to_dict(), ...}
			}
		object_relations = [{src: int, tgt: int, lbl: str, weight: float}, ...]
		class_nodes = [{id: str, data: class_node_data}, ...]
			class_node_data = {
				order: int,
				(optional) descriptors = [descr_name, ...]
			}
		class_relations = [{src: str, tgt: str, lbl: str}, ...]
		member_nodes = [{id: int/str}, ...]
		member_relations = [{src: int/str, tgt: int/str}, ...]
		user_tools = [dict(), ...]
		queries = {name: querystr, ...}
		'''
		
		identifier = self.get_identifier()
		schema = self.get_schema()
		was_connected = self.is_connected()
		cursor = self.get_cursor()

		def save_table(name, columns, rows):
			table = sql.Identifier(schema, identifier + "#" + name)
			cursor.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table))
			cursor.execute(sql.SQL("CREATE TABLE {} ({})").format(table, sql.SQL(columns)))
			if rows:
				cursor.execute(
					sql.SQL("INSERT INTO {table} SELECT * FROM pg_catalog.json_populate_recordset(NULL::{table}, %s)")
					.format(table=table),
					(json.dumps(rows),),
				)

		src_ = GRAPH_ATTRS["source"]
		tgt_ = GRAPH_ATTRS["target"]
		lbl_ = GRAPH_ATTRS["key"]
		id_ = GRAPH_ATTRS["name"]

		try:
			with cursor.connection:
				save_table("db_meta", "variable TEXT, value TEXT", [
					{"variable": variable, "value": json.dumps(value)}
					for variable, value in db_meta.items()
				])
				save_table("object_nodes", "id INTEGER, data TEXT", [
					{"id": node[id_], "data": json.dumps(node["data"])}
					for node in object_nodes
				])
				save_table("object_relations", "src INTEGER, tgt INTEGER, label TEXT, weight FLOAT", [
					{"src": rel[src_], "tgt": rel[tgt_], "label": rel[lbl_], "weight": rel.get("weight")}
					for rel in object_relations
				])
				save_table("class_nodes", "id TEXT, data TEXT", [
					{"id": node[id_], "data": json.dumps(node["data"])}
					for node in class_nodes
				])
				save_table("class_relations", "src TEXT, tgt TEXT, label TEXT", [
					{"src": rel[src_], "tgt": rel[tgt_], "label": rel[lbl_]}
					for rel in class_relations
				])
				save_table("member_nodes", "id TEXT", [
					{"id": json.dumps(node[id_])}
					for node in member_nodes
				])
				save_table("member_relations", "src TEXT, tgt TEXT", [
					{"src": json.dumps(rel[src_]), "tgt": json.dumps(rel[tgt_])}
					for rel in member_relations
				])
				save_table("user_tools", "data TEXT", [
					{"data": json.dumps(row)}
					for row in user_tools
				])
				save_table("queries", "title TEXT, querystr TEXT", [
					{"title": title, "querystr": json.dumps(query)}
					for title, query in queries.items()
				])
		finally:
			if not was_connected:
				self.disconnect()

		return True

	
	def __str__(self):
		
		return "PostgreSQL"
