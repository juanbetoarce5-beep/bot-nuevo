# bot_ciudadania_replit_db.py (Optimizada para Replit DB)

import os
import discord
from discord.ext import commands
from discord import app_commands, Interaction, Intents
from dotenv import load_dotenv
from replit import db # Nueva importación para la base de datos persistente de Replit
import datetime
import re

# --- 1. CONFIGURACIÓN E INICIALIZACIÓN DE ENTORNO ---

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
GUILD_ID = os.getenv('GUILD_ID')
CLIENT_ID = os.getenv('CLIENT_ID')

# --- CONFIGURACIÓN DE ROLES (¡REEMPLAZAR CON TUS ID REALES!) ---
ROL_STAFF_ID = 123456789012345678 # Rol general para Policía/Staff (ID real)

# --- 2. CONFIGURACIÓN Y FUNCIONES DE BASE DE DATOS (REPLIT DB) ---

# Replit DB es una base de datos clave-valor. Usaremos dos claves principales.
DB_KEY_CITIZENS = "citizens"
DB_KEY_ANTECEDENTES = "antecedentes"


def init_db():
    """Inicializa la DB si las claves no existen. Esto garantiza persistencia."""
    if DB_KEY_CITIZENS not in db:
        db[DB_KEY_CITIZENS] = {}  # {dni: {datos_ciudadano}}
    if DB_KEY_ANTECEDENTES not in db:
        db[DB_KEY_ANTECEDENTES] = [] # [{datos_antecedente}, {datos_antecedente}]
    print("✨ Base de datos Replit DB inicializada con éxito.")


# --- 3. CLASE DE AYUDA DE BASE DE DATOS (DB_Helper) ---

class DB_Helper:
    """Clase para encapsular todas las interacciones con la DB usando Replit DB."""
    
    # --- Funciones de Lectura/Obtención ---

    def get_citizen_by_dni(self, dni):
        """Busca un ciudadano por DNI."""
        citizens = db.get(DB_KEY_CITIZENS, {})
        # Devuelve el diccionario de datos del ciudadano o None
        return citizens.get(dni) 

    def get_dni_by_user(self, user_id):
        """Busca el DNI de un usuario iterando sobre los datos."""
        citizens = db.get(DB_KEY_CITIZENS, {})
        for dni, data in citizens.items():
            if data.get('user_id') == user_id:
                return dni
        return None
    
    def get_all_citizens(self):
        """Devuelve una lista de todos los ciudadanos registrados."""
        citizens = db.get(DB_KEY_CITIZENS, {})
        # Devolvemos una lista de los valores (los diccionarios de ciudadanos)
        return list(citizens.values())

    def get_antecedentes_by_dni(self, dni):
        """Obtiene la lista de antecedentes para un DNI específico."""
        antecedentes = db.get(DB_KEY_ANTECEDENTES, [])
        # Filtra la lista completa para encontrar solo los del DNI
        return [r for r in antecedentes if r['dni'] == dni]

    # --- Funciones de Escritura/Modificación ---

    def save_citizen(self, dni, data):
        """Guarda un nuevo ciudadano o actualiza uno existente."""
        citizens = db.get(DB_KEY_CITIZENS, {})
        citizens[dni] = data
        db[DB_KEY_CITIZENS] = citizens
    
    def update_citizen_field(self, dni, field, value):
        """Actualiza un solo campo de un ciudadano."""
        citizens = db.get(DB_KEY_CITIZENS, {})
        if dni in citizens:
            citizens[dni][field] = value
            db[DB_KEY_CITIZENS] = citizens
            return True
        return False
    
    def delete_citizen(self, dni):
        """Elimina la ficha del ciudadano y sus antecedentes."""
        citizens = db.get(DB_KEY_CITIZENS, {})
        if dni in citizens:
            del citizens[dni]
            db[DB_KEY_CITIZENS] = citizens
            self.delete_all_antecedentes(dni) # Llama a la función para borrar antecedentes
            return True
        return False

    def add_antecedente(self, dni, delito, descripcion, agente_id):
        """Añade un antecedente penal."""
        antecedentes = db.get(DB_KEY_ANTECEDENTES, [])
        
        # Encuentra el ID más alto existente para simular AUTOINCREMENT, si no, empieza en 1
        last_id = max([r['id'] for r in antecedentes]) if antecedentes else 0
        new_id = last_id + 1
        
        record = {
            'id': new_id,
            'dni': dni,
            'delito': delito,
            'descripcion': descripcion,
            'fecha_registro': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'agente_id': agente_id
        }
        antecedentes.append(record)
        db[DB_KEY_ANTECEDENTES] = antecedentes
        return new_id
    
    def delete_antecedente_by_id(self, record_id: int):
        """Borra un antecedente por su ID."""
        antecedentes = db.get(DB_KEY_ANTECEDENTES, [])
        initial_length = len(antecedentes)
        
        # Filtra la lista, manteniendo solo los registros cuyo ID no coincide
        antecedentes = [r for r in antecedentes if r['id'] != record_id]
        
        if len(antecedentes) < initial_length:
            db[DB_KEY_ANTECEDENTES] = antecedentes
            return True
        return False
    
    def delete_all_antecedentes(self, dni):
        """Elimina todos los antecedentes de un DNI."""
        antecedentes = db.get(DB_KEY_ANTECEDENTES, [])
        initial_length = len(antecedentes)
        
        # Filtra la lista, manteniendo solo los registros cuyo DNI no coincide
        antecedentes = [r for r in antecedentes if r['dni'] != dni]
        
        if len(antecedentes) < initial_length:
            db[DB_KEY_ANTECEDENTES] = antecedentes
            return initial_length - len(antecedentes)
        return 0


# --- 4. CLASE COG: CIUDADANOS (TODOS LOS COMANDOS) ---

class Ciudadanos(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_helper = DB_Helper()

    # --- Ayudante General: Obtener DNI por DNI o Usuario ---
    def _resolve_dni(self, dni: str, usuario: discord.Member):
        if dni:
            return dni
        elif usuario:
            return self.db_helper.get_dni_by_user(str(usuario.id))
        return None

    # --- Ayudante General: Función para generar el Embed Detallado (Unificado) ---
    async def _generate_detailed_embed(self, interaction: Interaction, target_dni: str):
        
        citizen = self.db_helper.get_citizen_by_dni(target_dni)

        if not citizen:
            return None

        antecedentes_count = len(self.db_helper.get_antecedentes_by_dni(target_dni))

        buscado_status = "🔴 **SÍ**" if citizen.get('busqueda_captura') == 1 else "🟢 No"
        
        embed = discord.Embed(
            title=f"👤 Ficha Ciudadana - {citizen['nombres']} {citizen['apellidos']}",
            description=f"Información de **{citizen['dni']}** | Usuario: <@{citizen['user_id']}>",
            color=discord.Color.green() 
        )
        
        # Fila 1: Datos de identificación
        embed.add_field(name='🆔 DNI', value=citizen['dni'], inline=True)
        embed.add_field(name='🎂 F. Nacimiento', value=citizen['fecha_nacimiento'], inline=True)
        embed.add_field(name='🌐 Nacionalidad', value=citizen['nacionalidad'], inline=True)
        
        # Fila 2: Sexo, Dirección y Estatus
        embed.add_field(name='⚧️ Sexo', value=citizen['sexo'], inline=True)
        embed.add_field(name='📍 Dirección', value=citizen['direccion'], inline=True)
        embed.add_field(name='🚨 Búsqueda y Captura', value=buscado_status, inline=True)

        # Fila 3: Antecedentes
        arrestos_status = f"**{antecedentes_count}** Registros. (Ver con /antecedentes_penales)" if antecedentes_count > 0 else "Ninguno."
        embed.add_field(name='⚖️ Arrestos', value=arrestos_status, inline=False)
        
        # Campos no implementados (Placeholder visual)
        embed.add_field(name='⚠️ Licencias de Conducir Activas', value="Ninguna (No implementado).", inline=False)
        embed.add_field(name='🔫 Licencias de Armas Activas', value="Ninguna (No implementado).", inline=False)
        embed.add_field(name='💵 Multas Pendientes', value="Ninguna (No implementado).", inline=False)
        
        return embed

    # -------------------------------------------------------------
    #             COMANDOS PÚBLICOS
    # -------------------------------------------------------------

    @app_commands.command(name='registrar_ciudadano', description='Registra tu información como ciudadano.')
    @app_commands.describe(
        nombres='Tus nombres.', apellidos='Tus apellidos.', fecha_nacimiento='Tu fecha de nacimiento (DD-MM-AAAA).', 
        nacionalidad='Tu nacionalidad.', sexo='Tu sexo.', dni='Tu Número de DNI (debe tener 9 dígitos).', 
        direccion='Tu dirección.'
    )
    @app_commands.choices(sexo=[app_commands.Choice(name='Masculino', value='Masculino'), app_commands.Choice(name='Femenino', value='Femenino')])
    async def registrar_ciudadano(self, interaction: Interaction, nombres: str, apellidos: str, fecha_nacimiento: str, nacionalidad: str, sexo: str, dni: str, direccion: str):
        await interaction.response.defer(ephemeral=True)
        user_id = str(interaction.user.id)

        if self.db_helper.get_dni_by_user(user_id):
            return await interaction.followup.send(f"❌ Ya tienes un personaje registrado.", ephemeral=True)
        
        if not re.match(r'^\d{9}$', dni):
            return await interaction.followup.send('❌ El DNI debe ser un número de 9 dígitos.', ephemeral=True)

        if self.db_helper.get_citizen_by_dni(dni):
            return await interaction.followup.send('❌ Este DNI ya está registrado por otro ciudadano.', ephemeral=True)

        try:
            # Crea el diccionario de datos del ciudadano
            citizen_data = {
                'dni': dni,
                'user_id': user_id,
                'nombres': nombres,
                'apellidos': apellidos,
                'fecha_nacimiento': fecha_nacimiento,
                'nacionalidad': nacionalidad,
                'sexo': sexo,
                'direccion': direccion,
                'busqueda_captura': 0 
            }
            self.db_helper.save_citizen(dni, citizen_data)

            await interaction.followup.send(
                f"✅ Ciudadano **{nombres} {apellidos}** registrado con DNI **{dni}**.",
                ephemeral=False
            )
        except Exception as e:
            await interaction.followup.send(f"❌ Ocurrió un error al registrar el ciudadano: {e}", ephemeral=True)
    
    @app_commands.command(name='ver_ciudadano', description='Muestra la información COMPLETA de un ciudadano (Público).')
    @app_commands.describe(dni='El DNI a consultar.', usuario='Menciona al usuario cuyo DNI quieres buscar.')
    async def ver_ciudadano(self, interaction: Interaction, dni: str = None, usuario: discord.Member = None):
        await interaction.response.defer(ephemeral=True)

        if not dni and not usuario:
            usuario = interaction.user
            
        target_dni = self._resolve_dni(dni, usuario)

        if not target_dni:
            return await interaction.followup.send('❌ Ciudadano no encontrado o no registrado.', ephemeral=True)

        embed = await self._generate_detailed_embed(interaction, target_dni)
        
        if embed is None:
            return await interaction.followup.send(f'❌ Ciudadano con DNI **{target_dni}** no encontrado.', ephemeral=True)

        await interaction.followup.send(embed=embed, ephemeral=False)

    # -------------------------------------------------------------
    #                 COMANDOS ADMIN (Staff/Policía)
    # -------------------------------------------------------------
        
    @app_commands.command(name='cambiar_busqueda_captura', description='Alterna el estado de Búsqueda y Captura de un ciudadano (Admin).')
    @app_commands.checks.has_any_role(ROL_STAFF_ID)
    @app_commands.describe(dni='DNI del ciudadano.', estado='Estado: 1 para Buscado, 0 para No Buscado.')
    @app_commands.choices(estado=[app_commands.Choice(name='Buscado (Sí)', value=1), app_commands.Choice(name='No Buscado', value=0)])
    async def cambiar_busqueda_captura(self, interaction: Interaction, dni: str, estado: int):
        await interaction.response.defer(ephemeral=True)
        
        citizen = self.db_helper.get_citizen_by_dni(dni)
        if not citizen:
            return await interaction.followup.send(f"❌ Ciudadano con DNI **{dni}** no encontrado.", ephemeral=True)
        
        status_text = "¡BUSCADO Y CAPTURADO! 🔴" if estado == 1 else "Eliminado de la lista de búsqueda 🟢"
        
        try:
            self.db_helper.update_citizen_field(dni, 'busqueda_captura', estado)

            await interaction.followup.send(
                f"🚨 **{citizen['nombres']} {citizen['apellidos']}** ({dni}) ha sido actualizado a: **{status_text}**.", 
                ephemeral=False
            )
        except Exception as e:
            await interaction.followup.send(f"❌ Error DB al actualizar estado: {e}", ephemeral=True)

    @app_commands.command(name='antecedentes_penales', description='Muestra los antecedentes penales de un ciudadano por su DNI (Admin).')
    @app_commands.checks.has_any_role(ROL_STAFF_ID)
    @app_commands.describe(dni='El DNI del ciudadano a buscar.')
    async def antecedentes_penales(self, interaction: Interaction, dni: str):
        await interaction.response.defer(ephemeral=True)

        citizen_data = self.db_helper.get_citizen_by_dni(dni)
        if not citizen_data:
            return await interaction.followup.send(f"❌ No se encontró un ciudadano con DNI **{dni}**.", ephemeral=True)
            
        records = self.db_helper.get_antecedentes_by_dni(dni)

        nombre_completo = f"{citizen_data['nombres']} {citizen_data['apellidos']}" 
        
        if not records:
            return await interaction.followup.send(f"📄 **{nombre_completo}** no tiene antecedentes penales registrados.", ephemeral=True)

        embed = discord.Embed(title=f"📝 Antecedentes Penales de {nombre_completo}", color=discord.Color.red())
        
        for record in records:
            value = (
                f"**Delito:** {record['delito']}\n"
                f"**Descripción:** {record['descripcion'] or 'N/A'}\n"
                f"**Fecha:** {record['fecha_registro']}\n"
                f"**Agente:** <@{record['agente_id']}>"
            )
            embed.add_field(name=f"ID: {record['id']}", value=value, inline=False)
            
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name='agregar_antecedente', description='Añade un antecedente penal a un ciudadano (Admin).')
    @app_commands.checks.has_any_role(ROL_STAFF_ID)
    @app_commands.describe(dni='DNI del ciudadano.', delito='Delito cometido.', descripcion='Descripción detallada de la falta/crimen.')
    async def agregar_antecedente(self, interaction: Interaction, dni: str, delito: str, descripcion: str):
        await interaction.response.defer(ephemeral=True)
        
        if not self.db_helper.get_citizen_by_dni(dni):
            return await interaction.followup.send(f"❌ Ciudadano con DNI **{dni}** no encontrado.", ephemeral=True)
        
        try:
            last_id = self.db_helper.add_antecedente(dni, delito, descripcion, str(interaction.user.id))

            await interaction.followup.send(
                f"✅ Antecedente registrado al DNI **{dni}**.\n"
                f"ID del Antecedente: **{last_id}**\n"
                f"Delito: **{delito}**", 
                ephemeral=False
            )
        except Exception as e:
            await interaction.followup.send(f"❌ Error DB al registrar antecedente: {e}", ephemeral=True)

    @app_commands.command(name='borrar_antecedente', description='Borra un antecedente por su ID (Admin).')
    @app_commands.checks.has_any_role(ROL_STAFF_ID)
    @app_commands.describe(id='El ID del antecedente a borrar.')
    async def borrar_antecedente(self, interaction: Interaction, id: int):
        await interaction.response.defer(ephemeral=True)
        
        try:
            if self.db_helper.delete_antecedente_by_id(id):
                await interaction.followup.send(f"✅ Antecedente con ID **{id}** eliminado correctamente.", ephemeral=True)
            else:
                await interaction.followup.send(f"❌ No se encontró un antecedente con ID **{id}**.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Error DB al borrar antecedente: {e}", ephemeral=True)

    @app_commands.command(name='limpiar_antecedentes', description='Elimina TODOS los antecedentes de un ciudadano (Admin).')
    @app_commands.checks.has_any_role(ROL_STAFF_ID)
    @app_commands.describe(dni='El DNI del ciudadano.')
    async def limpiar_antecedentes(self, interaction: Interaction, dni: str):
        await interaction.response.defer(ephemeral=True)

        if not self.db_helper.get_citizen_by_dni(dni):
            return await interaction.followup.send(f"❌ Ciudadano con DNI **{dni}** no encontrado.", ephemeral=True)
            
        try:
            deleted_rows = self.db_helper.delete_all_antecedentes(dni)
            
            await interaction.followup.send(f"🚨 **Advertencia:** Se han eliminado **{deleted_rows}** antecedentes penales del ciudadano con DNI **{dni}**.", ephemeral=False)
        except Exception as e:
            await interaction.followup.send(f"❌ Error DB al limpiar antecedentes: {e}", ephemeral=True)

    @app_commands.command(name='eliminar_ciudadano', description='Elimina la ficha COMPLETA de un ciudadano (Admin).')
    @app_commands.checks.has_any_role(ROL_STAFF_ID)
    @app_commands.describe(dni='El DNI del ciudadano a eliminar.')
    async def eliminar_ciudadano(self, interaction: Interaction, dni: str):
        await interaction.response.defer(ephemeral=True)

        citizen = self.db_helper.get_citizen_by_dni(dni)
        if not citizen:
            return await interaction.followup.send(f"❌ Ciudadano con DNI **{dni}** no encontrado.", ephemeral=True)

        nombre_completo = f"{citizen['nombres']} {citizen['apellidos']}"
        
        try:
            if self.db_helper.delete_citizen(dni):
                await interaction.followup.send(f"💀 Ciudadano **{nombre_completo}** con DNI **{dni}** y todos sus registros han sido **ELIMINADOS**.", ephemeral=False)
            else:
                 await interaction.followup.send(f"❌ Error al eliminar el ciudadano.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Error DB al eliminar ciudadano: {e}", ephemeral=True)

    @app_commands.command(name='registrados', description='Muestra a todos los personajes registrados en la base de datos (Admin).')
    @app_commands.checks.has_any_role(ROL_STAFF_ID)
    async def registrados(self, interaction: Interaction):
        await interaction.response.defer(ephemeral=True)
        
        citizens = self.db_helper.get_all_citizens()
        
        if not citizens:
            return await interaction.followup.send("⚠️ No hay ciudadanos registrados en la base de datos.", ephemeral=True)

        citizen_list = []
        for c in citizens:
            citizen_list.append(f"**[{c['dni']}]** {c['nombres']} {c['apellidos']} - <@{c['user_id']}>")
        
        output = "\n".join(citizen_list)
        
        embed = discord.Embed(
            title=f"👥 Listado de Ciudadanos Registrados ({len(citizens)})",
            description=output,
            color=discord.Color.blue()
        )
        
        await interaction.followup.send(embed=embed, ephemeral=True)

    # --- 5. MANEJO DE ERRORES DE PERMISOS ---
    
    async def cog_app_command_error(self, interaction: Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingAnyRole):
            await interaction.response.send_message(
                "🚫 **Acceso Denegado:** No tienes el rol necesario para usar este comando.", 
                ephemeral=True
            )
            return
        
        print(f"Error sin capturar en el comando {interaction.command.name}: {error}")
        if not interaction.response.is_done():
            await interaction.response.send_message(f"❌ Error interno al ejecutar el comando.", ephemeral=True)


# --- 6. CLASE DE INICIALIZACIÓN Y ARRANQUE ---

class MainBot(commands.Bot):
    def __init__(self):
        # Intents necesarios
        intents = Intents.default()
        intents.members = True 
        
        super().__init__(
            command_prefix='!', 
            intents=intents,
            application_id=int(CLIENT_ID) if CLIENT_ID else None
        )
        self.guild_id = int(GUILD_ID) if GUILD_ID else None
        
        init_db() # Inicializa la Replit DB

    async def on_ready(self):
        print(f'🤖 Bot conectado como {self.user} (ID: {self.user.id})')
        
        if self.guild_id:
            await self.add_cog(Ciudadanos(self), guilds=[discord.Object(id=self.guild_id)])
        else:
            await self.add_cog(Ciudadanos(self))

        await self.sync_commands()

    async def sync_commands(self):
        """Sincroniza los comandos de barra con el servidor de desarrollo."""
        if self.guild_id:
            guild = discord.Object(id=self.guild_id)
            synced = await self.tree.sync(guild=guild)
            print(f"✅ Sincronizados {len(synced)} comandos de barra en el servidor de pruebas.")
        else:
            synced = await self.tree.sync()
            print(f"✅ Sincronizados {len(synced)} comandos de barra globalmente.")


# --- 7. EJECUCIÓN FINAL ---

if __name__ == '__main__':
    if not TOKEN or not CLIENT_ID or not GUILD_ID:
        print("❌ Error: Asegúrate de que DISCORD_TOKEN, CLIENT_ID y GUILD_ID estén configurados correctamente en el archivo .env")
    else:
        bot = MainBot()
        bot.run(TOKEN)
    