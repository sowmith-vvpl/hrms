import { useState, useCallback } from 'react';
import { teamAPI } from '../services/api';

export function useTeams() {
  const [teams, setTeams] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const fetchTeams = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await teamAPI.getAll();
      setTeams(data);
      return { success: true, teams: data };
    } catch (err) {
      setError(err.message);
      return { success: false, error: err.message };
    } finally {
      setLoading(false);
    }
  }, []);

  const createTeam = useCallback(async (teamData) => {
    try {
      const result = await teamAPI.create(teamData);
      setTeams([...teams, result.team]);
      return { success: true, team: result.team, message: result.message };
    } catch (err) {
      return { success: false, error: err.message };
    }
  }, [teams]);

  const updateTeam = useCallback(async (teamId, teamData) => {
    try {
      const result = await teamAPI.update(teamId, teamData);
      setTeams(teams.map(t => t.team_id === teamId ? result.team : t));
      return { success: true, team: result.team, message: result.message };
    } catch (err) {
      return { success: false, error: err.message };
    }
  }, [teams]);

  const deactivateTeam = useCallback(async (teamId) => {
    try {
      const result = await teamAPI.deactivate(teamId);
      setTeams(teams.map(t => t.team_id === teamId ? { ...t, is_active: false } : t));
      return { success: true, message: result.message };
    } catch (err) {
      return { success: false, error: err.message };
    }
  }, [teams]);

  const deleteTeam = useCallback(async (teamId) => {
    try {
      const result = await teamAPI.delete(teamId);
      setTeams(teams.filter(t => t.team_id !== teamId));
      return { success: true, message: result.message };
    } catch (err) {
      return { success: false, error: err.message };
    }
  }, [teams]);

  const getTeamMembers = useCallback(async (teamId) => {
    try {
      const data = await teamAPI.getMembers(teamId);
      return { success: true, members: data.members, teamName: data.team_name };
    } catch (err) {
      return { success: false, error: err.message };
    }
  }, []);

  const addTeamMember = useCallback(async (teamId, userId, roleInTeam = 'Member') => {
    try {
      const result = await teamAPI.addMember(teamId, { user_id: userId, role_in_team: roleInTeam });
      return { success: true, message: result.message, member: result.member };
    } catch (err) {
      return { success: false, error: err.message };
    }
  }, []);

  const removeTeamMember = useCallback(async (teamId, userId) => {
    try {
      const result = await teamAPI.removeMember(teamId, userId);
      return { success: true, message: result.message };
    } catch (err) {
      return { success: false, error: err.message };
    }
  }, []);

  const updateMemberRole = useCallback(async (teamId, userId, roleInTeam) => {
    try {
      const result = await teamAPI.updateMemberRole(teamId, userId, { role_in_team: roleInTeam });
      return { success: true, message: result.message, member: result.member };
    } catch (err) {
      return { success: false, error: err.message };
    }
  }, []);

  const refreshTeams = useCallback(() => {
    return fetchTeams();
  }, [fetchTeams]);

  return {
    teams,
    setTeams,
    loading,
    error,
    fetchTeams,
    createTeam,
    updateTeam,
    deactivateTeam,
    deleteTeam,
    getTeamMembers,
    addTeamMember,
    removeTeamMember,
    updateMemberRole,
    refreshTeams,
  };
}
