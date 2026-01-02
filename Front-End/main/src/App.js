import React, {useEffect, useState} from 'react';
import { Typography, Container, Slider, Box, CircularProgress, Alert } from '@mui/material';
import TeamPicker from './components/TeamPicker';
import axios from 'axios';
import teamAssets from './components/team_info.json';
import './App.css';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000';

function App() {
  const [homeTeam, setHomeTeam] = useState(null);
  const [guestTeam, setGuestTeam] = useState(null);
  const [winningTeam, setWinningTeam] = useState(null);
  const [winningTeamPercentage, setWinningTeamPercentage] = useState(50);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [prediction, setPrediction] = useState(null);

  useEffect(() => {
    // Make prediction when both teams are selected
    if (homeTeam && guestTeam) {
      makePrediction();
    } else {
      // Reset prediction when teams are deselected
      setPrediction(null);
      setWinningTeamPercentage(50);
      setWinningTeam(null);
    }
  }, [homeTeam, guestTeam]);

  const makePrediction = async () => {
    if (!homeTeam || !guestTeam) return;
    
    setLoading(true);
    setError(null);
    
    try {
      const response = await axios.post(`${API_URL}/api/predict`, {
        homeTeam: homeTeam,
        awayTeam: guestTeam
      });
      
      const data = response.data;
      setPrediction(data);
      
      if (data.prediction === 'home') {
        setWinningTeam(homeTeam);
        setWinningTeamPercentage(data.homeWinProbability * 100);
      } else {
        setWinningTeam(guestTeam);
        setWinningTeamPercentage(data.awayWinProbability * 100);
      }
    } catch (err) {
      console.error('Prediction error:', err);
      setError(err.response?.data?.error || 'Failed to get prediction. Make sure the backend server is running.');
      setWinningTeamPercentage(50);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className='App'>
      <Container
        sx={{
          height: '15vh',
          display: 'flex',
          justifyContent: 'space-evenly',
          alignItems: 'center',
          padding: '10px',
        }}  
      >
        <img src="/assets/logo-nba.svg" alt="" width={150}/>
      </Container>
      <Container
        sx={{
          height: '25vh',
          display: 'flex',
          justifyContent: 'space-evenly',
          alignItems: 'center',
          padding: '10px',
        }}  
      >
        <TeamPicker 
          team={homeTeam}
          opTeam={guestTeam}
          setTeam = {setHomeTeam}
        />
        <Typography>VS</Typography>
        <TeamPicker 
          team={guestTeam}
          opTeam={homeTeam}
          setTeam={setGuestTeam}
        />
        </Container>
        <Container sx={{
          minHeight: '25vh',
          width: '75vh',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'center',
          padding: '20px',
          gap: '20px',
        }}>
          {error && (
            <Alert severity="error" sx={{ width: '100%', maxWidth: '600px' }}>
              {error}
            </Alert>
          )}
          
          {(homeTeam && guestTeam) && (
            <>
              {loading ? (
                <CircularProgress />
              ) : (
                <>
                  <Slider 
                    sx={{
                      width: '100%',
                      maxWidth: '600px',
                      height: 10,
                      padding: '15px 0',
                      color: 'transparent',
              
                      '& .MuiSlider-thumb': {
                        display: 'none',
                      },
              
                      '& .MuiSlider-track': {
                        backgroundColor: homeTeam.primary_color,
                        border: '2px solid ' + homeTeam.secondary_color,
                        borderRadius: 2,
                      },
              
                      '& .MuiSlider-rail': {
                        backgroundColor: guestTeam.primary_color,
                        border: '2px solid ' + guestTeam.secondary_color,
                        borderRadius: 2,
                        opacity: 1,
                      },
                    }}
                    value={winningTeamPercentage}
                    min={0}
                    max={100}
                    disabled
                  />
                  {prediction && (
                    <Box sx={{ textAlign: 'center', mt: 2 }}>
                      <Typography variant="h6" sx={{ mb: 1 }}>
                        Prediction
                      </Typography>
                      <Typography variant="h5" sx={{ 
                        fontWeight: 'bold',
                        color: winningTeam === homeTeam ? homeTeam.primary_color : guestTeam.primary_color
                      }}>
                        {winningTeam === homeTeam ? homeTeam.full_name : guestTeam.full_name}
                      </Typography>
                      <Typography variant="body1" sx={{ mt: 1 }}>
                        {winningTeamPercentage.toFixed(1)}% win probability
                      </Typography>
                      <Typography variant="body2" sx={{ mt: 1, color: 'text.secondary' }}>
                        {prediction.homeWinProbability > prediction.awayWinProbability 
                          ? `${homeTeam.full_name}: ${(prediction.homeWinProbability * 100).toFixed(1)}%`
                          : `${guestTeam.full_name}: ${(prediction.awayWinProbability * 100).toFixed(1)}%`}
                      </Typography>
                    </Box>
                  )}
                </>
              )}
            </>
          )}
        </Container>
    </div>
  );
}

export default App;
