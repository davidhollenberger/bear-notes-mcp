#!/usr/bin/env python3
"""
Bear Notes MCP Server - Simple Database Approach
Reads Bear notes directly from SQLite database (read-only).
Uses x-callback-url for write operations.
"""

import asyncio
import json
import sqlite3
import subprocess
import urllib.parse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime
from mcp.server import Server
from mcp import types
from mcp.server.stdio import stdio_server


class BearMCPServer:
    def __init__(self):
        self.server = Server("bear-notes")
        self.token = None
        self.db_path = Path.home() / "Library/Group Containers/9K33E3U3T4.net.shinyfrog.bear/Application Data/database.sqlite"
        self.setup_handlers()
    
    def setup_handlers(self):
        @self.server.list_tools()
        async def list_tools() -> List[types.Tool]:
            return [
                types.Tool(
                    name="search_notes",
                    description="Search Bear notes by term and optionally by tag",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "term": {"type": "string", "description": "Search term"},
                            "tag": {"type": "string", "description": "Optional tag to search within"}
                        },
                        "required": ["term"]
                    }
                ),
                types.Tool(
                    name="open_note",
                    description="Open a note by ID or title and return its content",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "id": {"type": "string", "description": "Note unique identifier"},
                            "title": {"type": "string", "description": "Note title"},
                            "header": {"type": "string", "description": "Optional header within the note"}
                        }
                    }
                ),
                types.Tool(
                    name="create_note",
                    description="Create a new note in Bear",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "title": {"type": "string", "description": "Note title"},
                            "text": {"type": "string", "description": "Note content"},
                            "tags": {"type": "string", "description": "Comma-separated list of tags"},
                            "timestamp": {"type": "boolean", "description": "Prepend current date/time"},
                            "pin": {"type": "boolean", "description": "Pin note to top"}
                        },
                        "required": ["text"]
                    }
                ),
                types.Tool(
                    name="add_text_to_note",
                    description="Add text to an existing note",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "id": {"type": "string", "description": "Note unique identifier"},
                            "title": {"type": "string", "description": "Note title"},
                            "text": {"type": "string", "description": "Text to add"},
                            "mode": {"type": "string", "enum": ["prepend", "append", "replace_all", "replace"], "description": "How to add the text"},
                            "new_line": {"type": "boolean", "description": "Force text on new line (for append mode)"},
                            "header": {"type": "string", "description": "Add to specific header"},
                            "timestamp": {"type": "boolean", "description": "Prepend current date/time"}
                        },
                        "required": ["text"]
                    }
                ),
                types.Tool(
                    name="get_tags",
                    description="Get all tags from Bear",
                    inputSchema={
                        "type": "object",
                        "properties": {}
                    }
                ),
                types.Tool(
                    name="open_tag",
                    description="Get all notes with a specific tag",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "Tag name or comma-separated list of tags"}
                        },
                        "required": ["name"]
                    }
                ),
                types.Tool(
                    name="get_untagged_notes",
                    description="Get all untagged notes",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "search": {"type": "string", "description": "Optional search term within untagged notes"}
                        }
                    }
                ),
                types.Tool(
                    name="get_todo_notes",
                    description="Get all notes with todos",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "search": {"type": "string", "description": "Optional search term within todo notes"}
                        }
                    }
                ),
                types.Tool(
                    name="get_today_notes",
                    description="Get today's notes",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "search": {"type": "string", "description": "Optional search term within today's notes"}
                        }
                    }
                ),
                types.Tool(
                    name="grab_url",
                    description="Create a new note from a web page URL",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "url": {"type": "string", "description": "URL to grab content from"},
                            "tags": {"type": "string", "description": "Comma-separated list of tags"},
                            "pin": {"type": "boolean", "description": "Pin note to top"}
                        },
                        "required": ["url"]
                    }
                ),
                types.Tool(
                    name="rename_tag",
                    description="Rename an existing tag",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "Current tag name"},
                            "new_name": {"type": "string", "description": "New tag name"}
                        },
                        "required": ["name", "new_name"]
                    }
                ),
                types.Tool(
                    name="delete_tag",
                    description="Delete an existing tag",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "Tag name to delete"}
                        },
                        "required": ["name"]
                    }
                ),
                types.Tool(
                    name="trash_note",
                    description="Move a note to trash",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "id": {"type": "string", "description": "Note unique identifier"},
                            "search": {"type": "string", "description": "Search term to find notes to trash"}
                        }
                    }
                )
            ]
        
        @self.server.call_tool()
        async def call_tool(name: str, arguments: Dict[str, Any]) -> List[types.TextContent]:
            try:
                if name == "search_notes":
                    result = await self.search_notes(**arguments)
                elif name == "open_note":
                    result = await self.open_note(**arguments)
                elif name == "create_note":
                    result = await self.create_note(**arguments)
                elif name == "add_text_to_note":
                    result = await self.add_text_to_note(**arguments)
                elif name == "get_tags":
                    result = await self.get_tags()
                elif name == "open_tag":
                    result = await self.open_tag(**arguments)
                elif name == "get_untagged_notes":
                    result = await self.get_untagged_notes(**arguments)
                elif name == "get_todo_notes":
                    result = await self.get_todo_notes(**arguments)
                elif name == "get_today_notes":
                    result = await self.get_today_notes(**arguments)
                elif name == "grab_url":
                    result = await self.grab_url(**arguments)
                elif name == "rename_tag":
                    result = await self.rename_tag(**arguments)
                elif name == "delete_tag":
                    result = await self.delete_tag(**arguments)
                elif name == "trash_note":
                    result = await self.trash_note(**arguments)
                else:
                    result = {"error": f"Unknown tool: {name}"}
                
                return [types.TextContent(type="text", text=json.dumps(result, indent=2))]
            except Exception as e:
                return [types.TextContent(type="text", text=f"Error: {str(e)}")]
    
    def _connect_to_db(self):
        """Connect to Bear's SQLite database"""
        if not self.db_path.exists():
            raise Exception(f"Bear database not found at {self.db_path}")
        return sqlite3.connect(str(self.db_path))
    
    def _format_timestamp(self, timestamp):
        """Convert Bear's timestamp to readable format"""
        if timestamp:
            # Bear uses Core Data timestamps (seconds since 2001-01-01)
            import datetime
            base_date = datetime.datetime(2001, 1, 1)
            return (base_date + datetime.timedelta(seconds=timestamp)).isoformat()
        return None
    
    async def _execute_bear_url(self, url: str) -> Dict[str, Any]:
        """Execute Bear URL for write operations"""
        try:
            process = await asyncio.create_subprocess_exec(
                'open', url,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            await process.communicate()
            return {"success": True, "message": "Command executed successfully"}
        except Exception as e:
            return {"error": f"Failed to execute Bear command: {str(e)}"}
    
    def _build_url(self, action: str, params: Dict[str, Any]) -> str:
        """Build Bear x-callback-url with parameters"""
        if self.token and action in ['tags', 'open-tag', 'untagged', 'todo', 'today', 'search']:
            params['token'] = self.token
        
        # Use quote_plus=False to avoid + symbols that Bear doesn't handle well
        encoded_params = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        return f"bear://x-callback-url/{action}?{encoded_params}"
    
    async def search_notes(self, term: str, tag: Optional[str] = None) -> Dict[str, Any]:
        """Search notes in Bear database"""
        try:
            conn = self._connect_to_db()
            cursor = conn.cursor()
            
            if tag:
                # Search within specific tag
                cursor.execute("""
                    SELECT DISTINCT n.ZUNIQUEIDENTIFIER, n.ZTITLE, n.ZTEXT, n.ZCREATIONDATE, n.ZMODIFICATIONDATE
                    FROM ZSFNOTE n
                    JOIN Z_5TAGS nt ON n.Z_PK = nt.Z_5NOTES
                    JOIN ZSFNOTETAG t ON nt.Z_13TAGS = t.Z_PK
                    WHERE (n.ZTITLE LIKE ? OR n.ZTEXT LIKE ?) 
                    AND t.ZTITLE LIKE ?
                    AND n.ZTRASHED = 0
                    ORDER BY n.ZMODIFICATIONDATE DESC
                    LIMIT 20
                """, (f"%{term}%", f"%{term}%", f"%{tag}%"))
            else:
                # Search all notes
                cursor.execute("""
                    SELECT ZUNIQUEIDENTIFIER, ZTITLE, ZTEXT, ZCREATIONDATE, ZMODIFICATIONDATE
                    FROM ZSFNOTE
                    WHERE (ZTITLE LIKE ? OR ZTEXT LIKE ?) 
                    AND ZTRASHED = 0
                    ORDER BY ZMODIFICATIONDATE DESC
                    LIMIT 20
                """, (f"%{term}%", f"%{term}%"))
            
            results = cursor.fetchall()
            conn.close()
            
            notes = []
            for row in results:
                notes.append({
                    "id": row[0],
                    "title": row[1] or "Untitled",
                    "content_preview": (row[2][:200] + "...") if row[2] and len(row[2]) > 200 else row[2],
                    "created": self._format_timestamp(row[3]),
                    "modified": self._format_timestamp(row[4])
                })
            
            return {
                "success": True,
                "search_term": term,
                "tag": tag,
                "found_notes": len(notes),
                "notes": notes
            }
            
        except Exception as e:
            return {"error": f"Search failed: {str(e)}"}
    
    async def open_note(self, id: Optional[str] = None, title: Optional[str] = None, 
                       header: Optional[str] = None) -> Dict[str, Any]:
        """Open a note and return its full content"""
        try:
            conn = self._connect_to_db()
            cursor = conn.cursor()
            
            if id:
                cursor.execute("""
                    SELECT ZUNIQUEIDENTIFIER, ZTITLE, ZTEXT, ZCREATIONDATE, ZMODIFICATIONDATE
                    FROM ZSFNOTE
                    WHERE ZUNIQUEIDENTIFIER = ? AND ZTRASHED = 0
                """, (id,))
            elif title:
                cursor.execute("""
                    SELECT ZUNIQUEIDENTIFIER, ZTITLE, ZTEXT, ZCREATIONDATE, ZMODIFICATIONDATE
                    FROM ZSFNOTE
                    WHERE ZTITLE = ? AND ZTRASHED = 0
                """, (title,))
            else:
                return {"error": "Either id or title must be provided"}
            
            result = cursor.fetchone()
            
            if result:
                # Get tags for this note
                cursor.execute("""
                    SELECT t.ZTITLE
                    FROM ZSFNOTETAG t
                    JOIN Z_5TAGS nt ON t.Z_PK = nt.Z_13TAGS
                    JOIN ZSFNOTE n ON nt.Z_5NOTES = n.Z_PK
                    WHERE n.ZUNIQUEIDENTIFIER = ?
                """, (result[0],))
                
                tags = [tag[0] for tag in cursor.fetchall()]
                conn.close()
                
                note_data = {
                    "id": result[0],
                    "title": result[1] or "Untitled",
                    "content": result[2] or "",
                    "tags": tags,
                    "created": self._format_timestamp(result[3]),
                    "modified": self._format_timestamp(result[4])
                }
                
                # If header is specified, try to find that section
                if header and result[2]:
                    lines = result[2].split('\n')
                    header_found = False
                    header_content = []
                    for line in lines:
                        if line.strip().startswith('#') and header.lower() in line.lower():
                            header_found = True
                            header_content.append(line)
                        elif header_found and line.strip().startswith('#'):
                            break
                        elif header_found:
                            header_content.append(line)
                    
                    if header_content:
                        note_data["header_content"] = '\n'.join(header_content)
                
                return {"success": True, "note": note_data}
            else:
                return {"error": "Note not found"}
                
        except Exception as e:
            return {"error": f"Failed to open note: {str(e)}"}
    
    async def get_tags(self) -> Dict[str, Any]:
        """Get all tags from Bear database"""
        try:
            conn = self._connect_to_db()
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT t.ZTITLE, COUNT(nt.Z_5NOTES) as note_count
                FROM ZSFNOTETAG t
                LEFT JOIN Z_5TAGS nt ON t.Z_PK = nt.Z_13TAGS
                LEFT JOIN ZSFNOTE n ON nt.Z_5NOTES = n.Z_PK AND n.ZTRASHED = 0
                GROUP BY t.ZTITLE
                ORDER BY t.ZTITLE
            """)
            
            results = cursor.fetchall()
            conn.close()
            
            tags = []
            for row in results:
                tags.append({
                    "name": row[0],
                    "note_count": row[1]
                })
            
            return {
                "success": True,
                "total_tags": len(tags),
                "tags": tags
            }
            
        except Exception as e:
            return {"error": f"Failed to get tags: {str(e)}"}
    
    async def open_tag(self, name: str) -> Dict[str, Any]:
        """Get all notes with a specific tag"""
        try:
            conn = self._connect_to_db()
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT DISTINCT n.ZUNIQUEIDENTIFIER, n.ZTITLE, n.ZTEXT, n.ZCREATIONDATE, n.ZMODIFICATIONDATE
                FROM ZSFNOTE n
                JOIN Z_5TAGS nt ON n.Z_PK = nt.Z_5NOTES
                JOIN ZSFNOTETAG t ON nt.Z_13TAGS = t.Z_PK
                WHERE t.ZTITLE LIKE ? AND n.ZTRASHED = 0
                ORDER BY n.ZMODIFICATIONDATE DESC
            """, (f"%{name}%",))
            
            results = cursor.fetchall()
            conn.close()
            
            notes = []
            for row in results:
                notes.append({
                    "id": row[0],
                    "title": row[1] or "Untitled",
                    "content_preview": (row[2][:200] + "...") if row[2] and len(row[2]) > 200 else row[2],
                    "created": self._format_timestamp(row[3]),
                    "modified": self._format_timestamp(row[4])
                })
            
            return {
                "success": True,
                "tag": name,
                "note_count": len(notes),
                "notes": notes
            }
            
        except Exception as e:
            return {"error": f"Failed to get notes for tag '{name}': {str(e)}"}
    
    async def get_untagged_notes(self, search: Optional[str] = None) -> Dict[str, Any]:
        """Get all untagged notes"""
        try:
            conn = self._connect_to_db()
            cursor = conn.cursor()
            
            if search:
                cursor.execute("""
                    SELECT n.ZUNIQUEIDENTIFIER, n.ZTITLE, n.ZTEXT, n.ZCREATIONDATE, n.ZMODIFICATIONDATE
                    FROM ZSFNOTE n
                    WHERE n.Z_PK NOT IN (
                        SELECT DISTINCT nt.Z_5NOTES FROM Z_5TAGS nt
                    )
                    AND (n.ZTITLE LIKE ? OR n.ZTEXT LIKE ?)
                    AND n.ZTRASHED = 0
                    ORDER BY n.ZMODIFICATIONDATE DESC
                """, (f"%{search}%", f"%{search}%"))
            else:
                cursor.execute("""
                    SELECT n.ZUNIQUEIDENTIFIER, n.ZTITLE, n.ZTEXT, n.ZCREATIONDATE, n.ZMODIFICATIONDATE
                    FROM ZSFNOTE n
                    WHERE n.Z_PK NOT IN (
                        SELECT DISTINCT nt.Z_5NOTES FROM Z_5TAGS nt
                    )
                    AND n.ZTRASHED = 0
                    ORDER BY n.ZMODIFICATIONDATE DESC
                    LIMIT 20
                """)
            
            results = cursor.fetchall()
            conn.close()
            
            notes = []
            for row in results:
                notes.append({
                    "id": row[0],
                    "title": row[1] or "Untitled",
                    "content_preview": (row[2][:200] + "...") if row[2] and len(row[2]) > 200 else row[2],
                    "created": self._format_timestamp(row[3]),
                    "modified": self._format_timestamp(row[4])
                })
            
            return {
                "success": True,
                "search_term": search,
                "note_count": len(notes),
                "notes": notes
            }
            
        except Exception as e:
            return {"error": f"Failed to get untagged notes: {str(e)}"}
    
    async def get_todo_notes(self, search: Optional[str] = None) -> Dict[str, Any]:
        """Get all notes containing todos"""
        try:
            conn = self._connect_to_db()
            cursor = conn.cursor()
            
            todo_pattern = "%- [ ]%" if not search else f"%- [ ]%{search}%"
            
            cursor.execute("""
                SELECT ZUNIQUEIDENTIFIER, ZTITLE, ZTEXT, ZCREATIONDATE, ZMODIFICATIONDATE
                FROM ZSFNOTE
                WHERE ZTEXT LIKE ? AND ZTRASHED = 0
                ORDER BY ZMODIFICATIONDATE DESC
                LIMIT 20
            """, (todo_pattern,))
            
            results = cursor.fetchall()
            conn.close()
            
            notes = []
            for row in results:
                # Extract todo items from the content
                todo_items = []
                if row[2]:
                    lines = row[2].split('\n')
                    for line in lines:
                        if '- [ ]' in line:
                            todo_items.append(line.strip())
                
                notes.append({
                    "id": row[0],
                    "title": row[1] or "Untitled",
                    "content_preview": (row[2][:200] + "...") if row[2] and len(row[2]) > 200 else row[2],
                    "todo_items": todo_items[:5],  # Show first 5 todos
                    "created": self._format_timestamp(row[3]),
                    "modified": self._format_timestamp(row[4])
                })
            
            return {
                "success": True,
                "search_term": search,
                "note_count": len(notes),
                "notes": notes
            }
            
        except Exception as e:
            return {"error": f"Failed to get todo notes: {str(e)}"}
    
    async def get_today_notes(self, search: Optional[str] = None) -> Dict[str, Any]:
        """Get today's notes"""
        try:
            conn = self._connect_to_db()
            cursor = conn.cursor()
            
            # Calculate today's timestamp (Bear uses Core Data timestamps)
            from datetime import datetime, timedelta
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            base_date = datetime(2001, 1, 1)
            today_timestamp = (today - base_date).total_seconds()
            
            if search:
                cursor.execute("""
                    SELECT ZUNIQUEIDENTIFIER, ZTITLE, ZTEXT, ZCREATIONDATE, ZMODIFICATIONDATE
                    FROM ZSFNOTE
                    WHERE ZCREATIONDATE >= ? 
                    AND (ZTITLE LIKE ? OR ZTEXT LIKE ?)
                    AND ZTRASHED = 0
                    ORDER BY ZMODIFICATIONDATE DESC
                """, (today_timestamp, f"%{search}%", f"%{search}%"))
            else:
                cursor.execute("""
                    SELECT ZUNIQUEIDENTIFIER, ZTITLE, ZTEXT, ZCREATIONDATE, ZMODIFICATIONDATE
                    FROM ZSFNOTE
                    WHERE ZCREATIONDATE >= ? AND ZTRASHED = 0
                    ORDER BY ZMODIFICATIONDATE DESC
                """, (today_timestamp,))
            
            results = cursor.fetchall()
            conn.close()
            
            notes = []
            for row in results:
                notes.append({
                    "id": row[0],
                    "title": row[1] or "Untitled",
                    "content_preview": (row[2][:200] + "...") if row[2] and len(row[2]) > 200 else row[2],
                    "created": self._format_timestamp(row[3]),
                    "modified": self._format_timestamp(row[4])
                })
            
            return {
                "success": True,
                "search_term": search,
                "note_count": len(notes),
                "notes": notes
            }
            
        except Exception as e:
            return {"error": f"Failed to get today's notes: {str(e)}"}
    
    # Write operations using x-callback-url
    async def create_note(self, text: str, title: Optional[str] = None, 
                         tags: Optional[str] = None, timestamp: Optional[bool] = None,
                         pin: Optional[bool] = None) -> Dict[str, Any]:
        """Create a new note"""
        params = {"text": text}
        
        if title:
            params["title"] = title
        if tags:
            params["tags"] = tags
        if timestamp:
            params["timestamp"] = "yes"
        if pin:
            params["pin"] = "yes"
        
        url = self._build_url("create", params)
        return await self._execute_bear_url(url)
    
    async def add_text_to_note(self, text: str, id: Optional[str] = None, 
                              title: Optional[str] = None, mode: str = "append",
                              new_line: Optional[bool] = None, header: Optional[str] = None,
                              timestamp: Optional[bool] = None) -> Dict[str, Any]:
        """Add text to an existing note"""
        params = {"text": text, "mode": mode}
        
        if id:
            params["id"] = id
        elif title:
            params["title"] = title
        else:
            return {"error": "Either id or title must be provided"}
        
        if new_line:
            params["new_line"] = "yes"
        if header:
            params["header"] = header
        if timestamp:
            params["timestamp"] = "yes"
        
        url = self._build_url("add-text", params)
        return await self._execute_bear_url(url)
    
    async def grab_url(self, url: str, tags: Optional[str] = None, 
                      pin: Optional[bool] = None) -> Dict[str, Any]:
        """Create note from web page"""
        params = {"url": url}
        
        if tags:
            params["tags"] = tags
        if pin:
            params["pin"] = "yes"
        
        bear_url = self._build_url("grab-url", params)
        return await self._execute_bear_url(bear_url)
    
    async def rename_tag(self, name: str, new_name: str) -> Dict[str, Any]:
        """Rename a tag"""
        url = self._build_url("rename-tag", {"name": name, "new_name": new_name})
        return await self._execute_bear_url(url)
    
    async def delete_tag(self, name: str) -> Dict[str, Any]:
        """Delete a tag"""
        url = self._build_url("delete-tag", {"name": name})
        return await self._execute_bear_url(url)
    
    async def trash_note(self, id: Optional[str] = None, 
                        search: Optional[str] = None) -> Dict[str, Any]:
        """Move note(s) to trash"""
        params = {}
        if id:
            params["id"] = id
        elif search:
            params["search"] = search
        else:
            return {"error": "Either id or search must be provided"}
        
        url = self._build_url("trash", params)
        return await self._execute_bear_url(url)


async def main():
    """Main entry point"""
    server = BearMCPServer()
    
    # Set the Bear API token from environment
    import os
    server.token = os.environ.get('BEAR_API_TOKEN')
    
    async with stdio_server() as (read_stream, write_stream):
        await server.server.run(
            read_stream, write_stream, server.server.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())