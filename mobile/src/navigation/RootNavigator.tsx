import React from 'react';
import { View, ActivityIndicator, StyleSheet } from 'react-native';
import { NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { useAuth } from '../context/AuthContext';
import { LoginScreen } from '../screens/auth/LoginScreen';
import { RegisterScreen } from '../screens/auth/RegisterScreen';
import { VaultHomeScreen } from '../screens/vault/VaultHomeScreen';
import { ItemDetailScreen } from '../screens/vault/ItemDetailScreen';
import { ImportCsvScreen } from '../screens/vault/ImportCsvScreen';
import { GuidedScanScreen } from '../screens/scan/GuidedScanScreen';
import { IntakeReviewScreen } from '../screens/scan/IntakeReviewScreen';
import { PortfolioScreen } from '../screens/portfolio/PortfolioScreen';
import { SettingsScreen } from '../screens/settings/SettingsScreen';
import { Shield, Camera, PieChart, Settings } from 'lucide-react-native';

const Stack = createNativeStackNavigator();
const Tab = createBottomTabNavigator();
const VaultStackNav = createNativeStackNavigator();
const ScanStackNav = createNativeStackNavigator();

function VaultStack() {
  return (
    <VaultStackNav.Navigator
      screenOptions={{
        headerStyle: { backgroundColor: '#0B0F19' },
        headerTintColor: '#F8FAFC',
        headerTitleStyle: { fontWeight: '700' },
      }}
    >
      <VaultStackNav.Screen
        name="VaultHome"
        component={VaultHomeScreen}
        options={{ title: 'My Vault' }}
      />
      <VaultStackNav.Screen
        name="ItemDetail"
        component={ItemDetailScreen}
        options={{ title: 'Collectible Details' }}
      />
      <VaultStackNav.Screen
        name="ImportCsv"
        component={ImportCsvScreen}
        options={{ title: 'Import Collection' }}
      />
    </VaultStackNav.Navigator>
  );
}

function ScanStack() {
  return (
    <ScanStackNav.Navigator
      screenOptions={{
        headerStyle: { backgroundColor: '#0B0F19' },
        headerTintColor: '#F8FAFC',
        headerTitleStyle: { fontWeight: '700' },
      }}
    >
      <ScanStackNav.Screen
        name="GuidedScan"
        component={GuidedScanScreen}
        options={{ headerShown: false }}
      />
      <ScanStackNav.Screen
        name="IntakeReview"
        component={IntakeReviewScreen}
        options={{ title: 'Review & Catalog' }}
      />
    </ScanStackNav.Navigator>
  );
}

function MainTabs() {
  return (
    <Tab.Navigator
      screenOptions={{
        tabBarStyle: {
          backgroundColor: '#0B0F19',
          borderTopColor: '#1E293B',
          height: 60,
          paddingBottom: 8,
          paddingTop: 6,
        },
        tabBarActiveTintColor: '#F59E0B',
        tabBarInactiveTintColor: '#64748B',
        headerStyle: { backgroundColor: '#0B0F19' },
        headerTintColor: '#F8FAFC',
        headerTitleStyle: { fontWeight: '700' },
      }}
    >
      <Tab.Screen
        name="VaultTab"
        component={VaultStack}
        options={{
          headerShown: false,
          tabBarLabel: 'Vault',
          tabBarIcon: ({ color, size }) => <Shield color={color} size={size} />,
        }}
      />
      <Tab.Screen
        name="ScanTab"
        component={ScanStack}
        options={{
          headerShown: false,
          tabBarLabel: 'Scan',
          tabBarIcon: ({ color, size }) => <Camera color={color} size={size} />,
        }}
        listeners={({ navigation }) => ({
          tabPress: () => {
            navigation.navigate('ScanTab', {
              screen: 'GuidedScan',
              params: { resetToken: Date.now() },
            });
          },
        })}
      />
      <Tab.Screen
        name="PortfolioTab"
        component={PortfolioScreen}
        options={{
          title: 'Portfolio & Spots',
          tabBarLabel: 'Portfolio',
          tabBarIcon: ({ color, size }) => <PieChart color={color} size={size} />,
        }}
      />
      <Tab.Screen
        name="SettingsTab"
        component={SettingsScreen}
        options={{
          title: 'Settings',
          tabBarLabel: 'Settings',
          tabBarIcon: ({ color, size }) => <Settings color={color} size={size} />,
        }}
      />
    </Tab.Navigator>
  );
}

export const RootNavigator: React.FC = () => {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#F59E0B" />
      </View>
    );
  }

  return (
    <NavigationContainer>
      <Stack.Navigator screenOptions={{ headerShown: false }}>
        {user ? (
          <Stack.Screen name="Main" component={MainTabs} />
        ) : (
          <>
            <Stack.Screen name="Login" component={LoginScreen} />
            <Stack.Screen name="Register" component={RegisterScreen} />
          </>
        )}
      </Stack.Navigator>
    </NavigationContainer>
  );
};

const styles = StyleSheet.create({
  loadingContainer: {
    flex: 1,
    backgroundColor: '#0B0F19',
    justifyContent: 'center',
    alignItems: 'center',
  },
});
