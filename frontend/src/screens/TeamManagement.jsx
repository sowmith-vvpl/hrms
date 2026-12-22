import { useState, useMemo, useEffect, Fragment } from 'react';
import {
  Plus,
  Eye,
  Edit2,
  Lock,
  Trash2,
  Search,
  Loader,
  X,
  Users as UsersIcon,
  AlertCircle,
  Check,
  ArrowUpDown,
  Building2,
} from 'lucide-react';
import { toast } from '../components/ui';
import { DepartmentManagementDrawer } from '../components/DepartmentManagementDrawer';
import { useTeams } from '../hooks/useTeams';
import { useUsers } from '../hooks/useUsers';
import { useDepartments } from '../hooks/useDepartments';


export function TeamManagement() {
  const { teams, loading: teamsLoading, error: teamsError, fetchTeams, createTeam, updateTeam, deactivateTeam, deleteTeam, getTeamMembers, addTeamMember, removeTeamMember } = useTeams();
  const { users } = useUsers();
  const {
    departments,
    loading: deptsLoading,
    fetchDepartments,
    createDepartment,
    updateDepartment,
    deactivateDepartment,
    reactivateDepartment,
    deleteDepartment,
  } = useDepartments();
  
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('team_name');
  const [sortOrder, setSortOrder] = useState('asc');
  const [loading, setLoading] = useState(false);
  const [showAddTeamModal, setShowAddTeamModal] = useState(false);
  const [showEditTeamModal, setShowEditTeamModal] = useState(false);
  const [showMembersDrawer, setShowMembersDrawer] = useState(false);
  const [showDepartmentsDrawer, setShowDepartmentsDrawer] = useState(false);
  const [selectedTeam, setSelectedTeam] = useState(null);
  const [teamMembers, setTeamMembers] = useState([]);
  const [teamTree, setTeamTree] = useState(null); // lead + people from the organization tree
  const [membersLoading, setMembersLoading] = useState(false);

  const [teamForm, setTeamForm] = useState({
    team_name: '',
    team_description: '',
    team_lead_id: '',
    department: '',
  });

  const [editingTeam, setEditingTeam] = useState(null);
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [teamToDelete, setTeamToDelete] = useState(null);

  // Load teams and departments on component mount
  useEffect(() => {
    fetchTeams();
    fetchDepartments(false);
  }, [fetchTeams, fetchDepartments]);

  // Filter and sort teams
  const filteredTeams = useMemo(() => {
    if (!teams || teams.length === 0) return [];
    
    let filtered = teams.filter(team => {
      if (!searchQuery) return true;
      const query = searchQuery.toLowerCase();
      return (
        (team.team_name && team.team_name.toLowerCase().includes(query)) ||
        (team.department && team.department.toLowerCase().includes(query)) ||
        (team.team_lead && team.team_lead.full_name.toLowerCase().includes(query)) ||
        (team.team_lead && team.team_lead.user_id.toLowerCase().includes(query)) ||
        (team.team_lead && team.team_lead.employee_id && team.team_lead.employee_id.toLowerCase().includes(query))
      );
    });

    // Sort teams
    filtered.sort((a, b) => {
      let aVal, bVal;
      
      switch(sortBy) {
        case 'team_name':
          aVal = a.team_name.toLowerCase();
          bVal = b.team_name.toLowerCase();
          break;
        case 'team_lead':
          aVal = (a.team_lead?.full_name || '').toLowerCase();
          bVal = (b.team_lead?.full_name || '').toLowerCase();
          break;
        case 'department':
          aVal = a.department.toLowerCase();
          bVal = b.department.toLowerCase();
          break;
        case 'member_count':
          aVal = a.member_count;
          bVal = b.member_count;
          break;
        case 'status':
          aVal = a.is_active ? 1 : 0;
          bVal = b.is_active ? 1 : 0;
          break;
        case 'created_date':
          aVal = new Date(a.created_date);
          bVal = new Date(b.created_date);
          break;
        default:
          return 0;
      }
      
      if (aVal < bVal) return sortOrder === 'asc' ? -1 : 1;
      if (aVal > bVal) return sortOrder === 'asc' ? 1 : -1;
      return 0;
    });

    return filtered;
  }, [teams, searchQuery, sortBy, sortOrder]);

  // Handle column sort
  const handleSort = (column) => {
    if (sortBy === column) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setSortBy(column);
      setSortOrder('asc');
    }
  };

  // Handle Add Team
  const handleAddTeam = async (e) => {
    e.preventDefault();
    
    if (!teamForm.team_name || !teamForm.department) {
      toast('Please fill in all required fields', 'error');
      return;
    }

    setLoading(true);
    try {
      const result = await createTeam(teamForm);
      if (result.success) {
        toast(`Team "${teamForm.team_name}" created successfully`, 'success');
        setShowAddTeamModal(false);
        setTeamForm({ team_name: '', team_description: '', team_lead_id: '', department: '' });
        fetchTeams();
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error adding team:', error);
      toast(error.message || 'Failed to create team', 'error');
    } finally {
      setLoading(false);
    }
  };

  // Handle Edit Team
  const handleEditTeam = (team) => {
    setEditingTeam(team);
    setTeamForm({
      team_name: team.team_name,
      team_description: team.team_description || '',
      team_lead_id: team.team_lead?.user_id || '',
      department: team.department,
    });
    setShowEditTeamModal(true);
  };

  // Handle Update Team
  const handleUpdateTeam = async (e) => {
    e.preventDefault();
    
    if (!teamForm.team_name || !teamForm.department) {
      toast('Please fill in all required fields', 'error');
      return;
    }

    setLoading(true);
    try {
      const result = await updateTeam(editingTeam.team_id, teamForm);
      if (result.success) {
        toast(`Team "${teamForm.team_name}" updated successfully`, 'success');
        setShowEditTeamModal(false);
        setEditingTeam(null);
        setTeamForm({ team_name: '', team_description: '', team_lead_id: '', department: '' });
        fetchTeams();
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error updating team:', error);
      toast(error.message || 'Failed to update team', 'error');
    } finally {
      setLoading(false);
    }
  };

  // Handle Deactivate Team
  const handleDeactivateTeam = async (team) => {
    setLoading(true);
    try {
      const result = await deactivateTeam(team.team_id);
      if (result.success) {
        toast(`Team "${team.team_name}" has been deactivated`, 'success');
        fetchTeams();
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error deactivating team:', error);
      toast(error.message || 'Failed to deactivate team', 'error');
    } finally {
      setLoading(false);
    }
  };

  // Handle Delete Team
  const handleDeleteTeam = async (team) => {
    setTeamToDelete(team);
    setShowDeleteModal(true);
  };

  const confirmDeleteTeam = async () => {
    if (!teamToDelete) return;
    
    setLoading(true);
    try {
      const result = await deleteTeam(teamToDelete.team_id);
      if (result.success) {
        toast(`Team "${teamToDelete.team_name}" has been permanently deleted`, 'success');
        setShowDeleteModal(false);
        setTeamToDelete(null);
        fetchTeams();
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error deleting team:', error);
      toast(error.message || 'Failed to delete team', 'error');
    } finally {
      setLoading(false);
    }
  };

  // Handle View Members
  const handleViewMembers = async (team) => {
    setSelectedTeam(team);
    setMembersLoading(true);
    try {
      const result = await getTeamMembers(team.team_id);
      if (result.success) {
        setTeamMembers(result.members || []);
        setTeamTree(result.tree || null);
        setShowMembersDrawer(true);
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error loading team members:', error);
      toast(error.message || 'Failed to load team members', 'error');
    } finally {
      setMembersLoading(false);
    }
  };

  // Handle Remove Member
  const handleRemoveMember = async (userId) => {
    if (!selectedTeam) return;
    
    try {
      const result = await removeTeamMember(selectedTeam.team_id, userId);
      if (result.success) {
        toast('Member removed from team', 'success');
        // Refresh members list
        const updatedResult = await getTeamMembers(selectedTeam.team_id);
        if (updatedResult.success) {
          setTeamMembers(updatedResult.members || []);
          setTeamTree(updatedResult.tree || null);
        }
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error removing member:', error);
      toast(error.message || 'Failed to remove member', 'error');
    }
  };

  const SortHeader = ({ column, label }) => (
    <button
      onClick={() => handleSort(column)}
      className="flex items-center gap-1 hover:text-gold-600 transition-colors"
    >
      {label}
      {sortBy === column && (
        <ArrowUpDown className="h-3.5 w-3.5" style={{ transform: sortOrder === 'desc' ? 'rotate(180deg)' : 'rotate(0deg)' }} />
      )}
    </button>
  );

  return (
    <Fragment>
      <div className="space-y-6 animate-fade-up">
        {/* Team Management Controls */}
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="relative flex-1 md:max-w-xs">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              placeholder="Search teams by name, dept, lead, or emp id..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="input-base w-full pl-9"
            />
          </div>
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
            <button
              onClick={() => setShowDepartmentsDrawer(true)}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-line bg-white px-4 py-2 text-[12.5px] font-semibold text-navy-800 transition-all hover:bg-slate-50 sm:w-auto"
            >
              <Building2 className="h-4 w-4" />
              Manage Departments
            </button>
            <button
              onClick={() => {
                setShowAddTeamModal(true);
                setTeamForm({ team_name: '', team_description: '', team_lead_id: '', department: '' });
              }}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-gold-500 px-4 py-2 text-[12.5px] font-semibold text-white transition-all hover:bg-gold-600 sm:w-auto"
            >
              <Plus className="h-4 w-4" />
              Add Team
            </button>
          </div>
        </div>

        {/* Error State */}
        {teamsError && (
          <div className="rounded-lg border-2 border-dashed border-rose-300 bg-rose-50 p-6 animate-fade-up">
            <div className="flex items-start gap-4">
              <AlertCircle className="h-6 w-6 flex-shrink-0 text-rose-600 mt-1" />
              <div>
                <h3 className="font-semibold text-rose-900 mb-2">Error Loading Teams</h3>
                <p className="text-sm text-rose-800">{teamsError}</p>
              </div>
            </div>
          </div>
        )}

        {/* Loading State */}
        {teamsLoading && !teamsError && (
          <div className="rounded-lg border border-line bg-slate-50 p-12 text-center">
            <Loader className="mx-auto h-8 w-8 text-gold-500 mb-3 animate-spin" />
            <p className="text-sm font-medium text-slate-600">Loading teams...</p>
          </div>
        )}

        {/* Teams Table */}
        {!teamsLoading && !teamsError && (
          <div className="animate-fade-up overflow-x-auto">
            {filteredTeams.length === 0 ? (
              <div className="rounded-lg border border-line bg-slate-50 p-12 text-center">
                <UsersIcon className="mx-auto h-12 w-12 text-slate-300 mb-3" />
                <p className="text-sm font-medium text-slate-600 mb-2">No Teams</p>
                <p className="text-xs text-slate-500 mb-4">Click "Add Team" to create the first team.</p>
                <button
                  onClick={() => {
                    setShowAddTeamModal(true);
                    setTeamForm({ team_name: '', team_description: '', team_lead_id: '', department: '' });
                  }}
                  className="inline-flex items-center gap-2 rounded-lg bg-gold-500 px-3 py-2 text-xs font-medium text-white hover:bg-gold-600 transition-all"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add Team
                </button>
              </div>
            ) : (
              <>
              {/* Mobile card list */}
              <div className="grid gap-3 md:hidden">
                {filteredTeams.map((team, idx) => (
                  <div
                    key={team.team_id}
                    className="card animate-fade-up p-4"
                    style={{ animationDelay: `${idx * 20}ms` }}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-bold text-navy-900">{team.team_name}</p>
                        <p className="mt-0.5 truncate text-xs text-slate-500">
                          Lead: {team.team_lead?.full_name || team.tree?.lead?.name || 'N/A'}{!team.team_lead && team.tree?.lead ? ' (org tree)' : ''}
                        </p>
                      </div>
                      <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                        team.is_active ? 'bg-green-100 text-green-800' : 'bg-slate-100 text-slate-700'
                      }`}>
                        {team.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-slate-500">
                      <span className="rounded-full bg-blue-100 px-2.5 py-0.5 font-semibold text-blue-800">
                        {team.department}
                      </span>
                      <span className="rounded-full bg-gold-100 px-2.5 py-0.5 font-semibold text-gold-700">
                        {team.member_count} members
                      </span>
                    </div>
                    <div className="mt-4 flex flex-wrap gap-2">
                      <button
                        onClick={() => handleViewMembers(team)}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-sky-200 px-3 py-2 text-[11px] font-medium text-sky-600 hover:bg-sky-50"
                      >
                        <Eye className="h-3.5 w-3.5" /> Members
                      </button>
                      <button
                        onClick={() => handleEditTeam(team)}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-blue-200 px-3 py-2 text-[11px] font-medium text-blue-600 hover:bg-blue-50"
                      >
                        <Edit2 className="h-3.5 w-3.5" /> Edit
                      </button>
                      <button
                        onClick={() => handleDeactivateTeam(team)}
                        disabled={!team.is_active}
                        className="inline-flex items-center justify-center rounded-lg border border-amber-200 px-3 py-2 text-amber-600 hover:bg-amber-50 disabled:opacity-50"
                        title="Deactivate team"
                      >
                        <Lock className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => handleDeleteTeam(team)}
                        className="inline-flex items-center justify-center rounded-lg border border-rose-200 px-3 py-2 text-rose-600 hover:bg-rose-50"
                        title="Delete team"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              <div className="card hidden overflow-hidden md:block">
                <div className="table-scroll">
                <table className="w-full min-w-[900px]">
                  {/* Table Header */}
                  <thead>
                    <tr className="border-b-2 border-line bg-slate-50">
                      <th className="px-4 py-3 text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 cursor-pointer hover:text-gold-600">
                        <SortHeader column="team_name" label="Team Name" />
                      </th>
                      <th className="px-4 py-3 text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 cursor-pointer hover:text-gold-600">
                        <SortHeader column="team_lead" label="Team Lead" />
                      </th>
                      <th className="px-4 py-3 text-left text-[11px] font-bold uppercase tracking-wider text-slate-700">
                        Emp ID
                      </th>
                      <th className="px-4 py-3 text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 cursor-pointer hover:text-gold-600">
                        <SortHeader column="department" label="Department" />
                      </th>
                      <th className="px-4 py-3 text-center text-[11px] font-bold uppercase tracking-wider text-slate-700 cursor-pointer hover:text-gold-600">
                        <SortHeader column="member_count" label="Members" />
                      </th>
                      <th className="px-4 py-3 text-center text-[11px] font-bold uppercase tracking-wider text-slate-700 cursor-pointer hover:text-gold-600">
                        <SortHeader column="status" label="Status" />
                      </th>
                      <th className="px-4 py-3 text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 cursor-pointer hover:text-gold-600">
                        <SortHeader column="created_date" label="Created Date" />
                      </th>
                      <th className="px-4 py-3 text-center text-[11px] font-bold uppercase tracking-wider text-slate-700">
                        Actions
                      </th>
                    </tr>
                  </thead>

                  {/* Table Body */}
                  <tbody>
                    {filteredTeams.map((team, idx) => (
                      <tr
                        key={team.team_id}
                        className="border-b border-line hover:bg-slate-50 transition-colors animate-fade-up"
                        style={{ animationDelay: `${idx * 20}ms` }}
                      >
                        {/* Team Name */}
                        <td className="px-4 py-3 text-sm font-medium text-navy-900">
                          {team.team_name}
                        </td>

                        {/* Team Lead */}
                        <td className="px-4 py-3 text-sm text-slate-700">
                          {team.team_lead?.full_name || team.tree?.lead?.name || 'N/A'}
                        </td>

                        {/* Employee ID */}
                        <td className="px-4 py-3 text-sm font-mono text-slate-600 bg-slate-50/50">
                          {team.team_lead?.employee_id || 'Not set'}
                        </td>

                        {/* Department */}
                        <td className="px-4 py-3 text-sm text-slate-700">
                          <span className="inline-flex items-center rounded-full bg-blue-100 px-2.5 py-0.5 text-xs font-semibold text-blue-800">
                            {team.department}
                          </span>
                        </td>

                        {/* Member Count */}
                        <td className="px-4 py-3 text-center text-sm font-semibold text-navy-900">
                          <span className="inline-flex items-center justify-center h-7 w-7 rounded-full bg-gold-100 text-gold-700">
                            {team.member_count}
                          </span>
                        </td>

                        {/* Status */}
                        <td className="px-4 py-3 text-center">
                          <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                            team.is_active
                              ? 'bg-green-100 text-green-800'
                              : 'bg-slate-100 text-slate-700'
                          }`}>
                            {team.is_active ? '✓ Active' : '✗ Inactive'}
                          </span>
                        </td>

                        {/* Created Date */}
                        <td className="px-4 py-3 text-sm text-slate-600">
                          {new Date(team.created_date).toLocaleDateString('en-US', {
                            day: '2-digit',
                            month: 'short',
                            year: 'numeric',
                          })}
                        </td>

                        {/* Actions */}
                        <td className="px-4 py-3">
                          <div className="flex items-center justify-center gap-2">
                            <button
                              onClick={() => handleViewMembers(team)}
                              className="inline-flex items-center justify-center h-8 w-8 rounded-lg border border-sky-200 hover:bg-sky-50 text-sky-600 transition-all"
                              title="View members"
                            >
                              <Eye className="h-4 w-4" />
                            </button>
                            <button
                              onClick={() => handleEditTeam(team)}
                              className="inline-flex items-center justify-center h-8 w-8 rounded-lg border border-blue-200 hover:bg-blue-50 text-blue-600 transition-all"
                              title="Edit team"
                            >
                              <Edit2 className="h-4 w-4" />
                            </button>
                            <button
                              onClick={() => handleDeactivateTeam(team)}
                              disabled={!team.is_active}
                              className="inline-flex items-center justify-center h-8 w-8 rounded-lg border border-amber-200 hover:bg-amber-50 text-amber-600 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                              title="Deactivate team"
                            >
                              <Lock className="h-4 w-4" />
                            </button>
                            <button
                              onClick={() => handleDeleteTeam(team)}
                              className="inline-flex items-center justify-center h-8 w-8 rounded-lg border border-rose-200 hover:bg-rose-50 text-rose-600 transition-all"
                              title="Delete team"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                </div>
              </div>
              </>
            )}
          </div>
        )}
      </div>

      {/* Add/Edit Team Modal */}
      {(showAddTeamModal || showEditTeamModal) && (
        <div className="modal-scrim">
          <div className="modal-panel relative animate-scale-in sm:max-w-lg">
            <button
              onClick={() => {
                setShowAddTeamModal(false);
                setShowEditTeamModal(false);
                setEditingTeam(null);
                setTeamForm({ team_name: '', team_description: '', team_lead_id: '', department: '' });
              }}
              className="absolute right-4 top-4 text-slate-500 hover:text-slate-700"
            >
              <X className="h-5 w-5" />
            </button>

            <h2 className="text-lg font-semibold text-navy-900 mb-4">
              {editingTeam ? 'Edit Team' : 'Create Team'}
            </h2>

            <form onSubmit={editingTeam ? handleUpdateTeam : handleAddTeam} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-2">Team Name *</label>
                <input
                  type="text"
                  value={teamForm.team_name}
                  onChange={(e) => setTeamForm({ ...teamForm, team_name: e.target.value })}
                  placeholder="e.g., Recruitment Team"
                  className="input-base w-full"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-2">Team Description</label>
                <textarea
                  value={teamForm.team_description}
                  onChange={(e) => setTeamForm({ ...teamForm, team_description: e.target.value })}
                  placeholder="Describe the team's purpose and responsibilities"
                  rows="3"
                  className="input-base w-full"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-2">Team Lead (optional: the organization tree can set it)</label>
                <select
                  value={teamForm.team_lead_id}
                  onChange={(e) => setTeamForm({ ...teamForm, team_lead_id: e.target.value })}
                  className="input-base w-full"
                >
                  <option value="">Select team lead</option>
                  {users && users.map(user => (
                    <option key={user.user_id} value={user.user_id}>
                      {user.full_name}{user.employee_id ? ` (${user.employee_id})` : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-2">Department *</label>
                <select
                  value={teamForm.department}
                  onChange={(e) => setTeamForm({ ...teamForm, department: e.target.value })}
                  className="input-base w-full"
                >
                  <option value="">
                    {deptsLoading ? 'Loading departments...' : 'Select department'}
                  </option>
                  {departments && departments.map(dept => (
                    <option key={dept.department_id} value={dept.department_name}>
                      {dept.department_name} {dept.department_code ? `(${dept.department_code})` : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex gap-3 pt-4 border-t border-line">
                <button
                  type="button"
                  onClick={() => {
                    setShowAddTeamModal(false);
                    setShowEditTeamModal(false);
                    setEditingTeam(null);
                    setTeamForm({ team_name: '', team_description: '', team_lead_id: '', department: '' });
                  }}
                  className="flex-1 rounded-lg border border-line px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 transition-all"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="flex-1 rounded-lg bg-gold-500 px-4 py-2 text-sm font-semibold text-white hover:bg-gold-600 transition-all disabled:opacity-50 flex items-center justify-center gap-2"
                >
                  {loading ? <Loader className="h-4 w-4 animate-spin" /> : null}
                  {editingTeam ? 'Update Team' : 'Create Team'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {showDeleteModal && teamToDelete && (
        <div className="modal-scrim">
          <div className="modal-panel animate-scale-in sm:max-w-sm">
            <h2 className="mb-2 text-lg font-semibold text-navy-900">Delete Team?</h2>
            <p className="mb-4 text-sm text-slate-600">
              Are you sure you want to permanently delete <strong>{teamToDelete.team_name}</strong>? This action cannot be undone and will also remove all team members associations.
            </p>

            <div className="flex flex-col-reverse gap-3 sm:flex-row">
              <button
                onClick={() => {
                  setShowDeleteModal(false);
                  setTeamToDelete(null);
                }}
                className="flex-1 rounded-lg border border-line px-4 py-2 text-sm font-semibold text-slate-700 transition-all hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                onClick={confirmDeleteTeam}
                disabled={loading}
                className="flex flex-1 items-center justify-center gap-2 rounded-lg bg-rose-500 px-4 py-2 text-sm font-semibold text-white transition-all hover:bg-rose-600 disabled:opacity-50"
              >
                {loading ? <Loader className="h-4 w-4 animate-spin" /> : null}
                Delete Permanently
              </button>
            </div>
          </div>
        </div>
      )}

      <DepartmentManagementDrawer
        open={showDepartmentsDrawer}
        onClose={() => {
          setShowDepartmentsDrawer(false);
          fetchDepartments(false);
        }}
        departments={departments}
        loading={deptsLoading}
        fetchDepartments={fetchDepartments}
        createDepartment={createDepartment}
        updateDepartment={updateDepartment}
        deactivateDepartment={deactivateDepartment}
        reactivateDepartment={reactivateDepartment}
        deleteDepartment={deleteDepartment}
      />

      {/* Team Members Drawer */}
      {showMembersDrawer && selectedTeam && (
        <div className="fixed inset-0 z-50 flex">
          <div className="absolute inset-0 bg-black/50" onClick={() => setShowMembersDrawer(false)} />
          <div className="relative ml-auto flex h-full w-full max-w-md flex-col bg-white shadow-2xl sm:rounded-l-lg">
            <div className="relative border-b border-line p-4 sm:p-6">
              <button
                onClick={() => setShowMembersDrawer(false)}
                className="absolute right-4 top-4 text-slate-500 hover:text-slate-700"
              >
                <X className="h-5 w-5" />
              </button>
              <h2 className="pr-8 text-lg font-semibold text-navy-900">Team Members</h2>
              <p className="mt-1 truncate text-sm text-slate-600">{selectedTeam.team_name}</p>
              <p className="mt-2 text-xs text-slate-500">
                {teamMembers.length} active member{teamMembers.length === 1 ? '' : 's'} with a login
                {teamTree ? ` · ${teamTree.member_count} on the organization tree` : ''}
              </p>
            </div>

            <div className="flex-1 overflow-y-auto p-4 safe-pb sm:p-6">
              {membersLoading ? (
                <div className="flex h-32 items-center justify-center">
                  <Loader className="h-6 w-6 animate-spin text-gold-500" />
                </div>
              ) : (teamMembers.length === 0 && !teamTree) ? (
                <div className="py-8 text-center">
                  <UsersIcon className="mx-auto mb-3 h-12 w-12 text-slate-300" />
                  <p className="text-sm text-slate-600">No members in this team yet</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {teamTree && (
                    <div className="rounded-lg border border-gold-500/30 bg-gold-500/5 p-3">
                      <p className="text-[10px] font-bold uppercase tracking-wider text-gold-700">From the organization tree</p>
                      <p className="mt-1 text-sm font-semibold text-navy-900">
                        {teamTree.lead.name} <span className="text-xs font-normal text-slate-500">· team lead</span>
                      </p>
                      {teamTree.members.length === 0 && <p className="mt-1 text-xs text-slate-500">No one reports to this lead yet.</p>}
                      <ul className="mt-1 space-y-0.5">
                        {teamTree.members.map((m) => (
                          <li key={m.name} className="text-xs text-slate-700">
                            {m.name}<span className="text-slate-400"> · {m.title}</span>
                            {!m.in_directory && <span className="text-amber-600"> · not in directory</span>}
                          </li>
                        ))}
                      </ul>
                      <p className="mt-2 text-[10px] text-slate-400">Add or move these people in the Organization Tree.</p>
                    </div>
                  )}
                  {teamMembers.map(member => (
                    <div
                      key={member.team_member_id}
                      className="flex items-center justify-between rounded-lg border border-line p-3 transition-all hover:bg-slate-50"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-navy-900">{member.user?.full_name}</p>
                        <p className="truncate text-xs text-slate-500">{member.user?.email}</p>
                        <p className="mt-1 font-mono text-xs text-slate-500">
                          Emp ID: {member.user?.employee_id || 'Not set'}
                        </p>
                        <p className="mt-1 text-xs font-medium text-gold-600">{member.role_in_team}</p>
                      </div>
                      <button
                        onClick={() => handleRemoveMember(member.user.user_id)}
                        className="ml-2 shrink-0 text-slate-400 transition-all hover:text-rose-600"
                        title="Remove member"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </Fragment>
  );
}
